from pathlib import Path

GIB = 2**30


def constrained_inference(host_available, gpu_available, settings):
    return (host_available < settings.get("min_ram_gib", 82) * GIB
            or gpu_available < 20 * GIB)


def free_ram():
    fields = Path("/proc/meminfo").read_text().splitlines()
    physical = next(int(line.split()[1]) * 1024 for line in fields if line.startswith("MemAvailable:"))
    bounds = (
        ("/sys/fs/cgroup", "memory.max", "memory.current", ("file", "shmem", "file_dirty", "file_writeback")),
        ("/sys/fs/cgroup/memory", "memory.limit_in_bytes", "memory.usage_in_bytes",
         ("total_cache", "total_shmem", "total_dirty", "total_writeback")),
    )
    for directory, limit, usage, (file, shmem, dirty, writeback) in bounds:
        root = Path(directory)
        try:
            cap = int((root / limit).read_text())
            used = int((root / usage).read_text())
            stats = {key: int(value) for key, value in (line.split() for line in
                    (root / "memory.stat").read_text().splitlines())}
            # Clean mapped checkpoint pages are reclaimable even while counted in memory.current.
            clean = stats.get(file, 0) - sum(stats.get(key, 0) for key in (shmem, dirty, writeback))
            cache = min(used, max(0, clean))
            physical = min(physical, cap - used + cache)
        except (ValueError, OSError):
            pass
    return max(0, physical)


def module_bytes(module):
    return sum(x.numel() * x.element_size() for x in (*module.parameters(), *module.buffers()))


def pin_offload_blocks(blocks, budget):
    """Keep host copies pinned across denoising steps within the RAM budget."""
    pinned = 0
    for block in blocks:
        if module_bytes(block) > budget - pinned:
            break
        for tensor in (*block.parameters(), *block.buffers()):
            if tensor.device.type != "cpu" or tensor.is_pinned() or not tensor.numel():
                continue
            try:
                tensor.data = tensor.data.pin_memory()
            except RuntimeError:
                return pinned
            pinned += tensor.numel() * tensor.element_size()
    return pinned


def dense_storage(tensor):
    stride = 1
    dimensions = sorted((step, size) for step, size in zip(tensor.stride(), tensor.shape) if size > 1)
    for step, size in dimensions:
        if step != stride:
            return False
        stride *= size
    return True


def packed_resident_weights(blocks, device, ranks=1, *, readers=1):
    """Pipeline mapped checkpoint reads and packed GPU transfers in block order."""
    from concurrent.futures import ThreadPoolExecutor

    import torch

    if type(readers) is not int or not 1 <= readers <= 4:
        raise ValueError("Resident weight readers must be between 1 and 4")
    blocks = list(blocks)
    batches = []
    alignment = 256
    for block in blocks:
        offset = 0
        tensors = []
        for tensor in (*block.parameters(), *block.buffers()):
            if (tensor.device.type != "cpu" or not tensor.numel() or tensor.layout != torch.strided
                    or type(tensor) not in (torch.Tensor, torch.nn.Parameter) or not dense_storage(tensor)):
                continue
            offset = (offset + alignment - 1) // alignment * alignment
            size = tensor.numel() * tensor.element_size()
            tensors.append((tensor, offset, size))
            offset += size
        batches.append((offset, tensors))
    capacity = max((size for size, _ in batches), default=0)
    if not capacity:
        return 0, 0
    readers = min(readers, len(batches), (free_ram() - 24 * GIB) // (capacity * ranks) - 1)
    if readers < 1:
        return 0, 0
    slots = readers + 1
    try:
        arenas = [torch.empty(capacity, dtype=torch.uint8, device="cpu", pin_memory=True)
                  for _ in range(slots)]
    except RuntimeError:
        return 0, 0
    copied = [None] * slots

    def read_batch(index):
        slot = index % slots
        if copied[slot] is not None:
            copied[slot].synchronize()
        _, tensors = batches[index]
        with torch.no_grad():
            for tensor, offset, size in tensors:
                data = tensor.as_strided((tensor.numel(),), (1,)).view(torch.uint8)
                arenas[slot].narrow(0, offset, size).copy_(data)

    stream = torch.cuda.current_stream(device)
    with ThreadPoolExecutor(max_workers=readers) as reader:
        pending = {index: reader.submit(read_batch, index) for index in range(min(len(batches), slots))}
        for index, (block, (size, tensors)) in enumerate(zip(blocks, batches, strict=True)):
            pending.pop(index).result()
            slot = index % slots
            storage = arenas[slot][:size].to(device, non_blocking=True)
            copied[slot] = stream.record_event()
            next_index = index + slots
            if next_index < len(batches):
                pending[next_index] = reader.submit(read_batch, next_index)
            replacements = {
                id(tensor): storage.narrow(0, offset, length).view(tensor.dtype).as_strided(tensor.shape, tensor.stride())
                for tensor, offset, length in tensors
            }

            def move(tensor):
                if id(tensor) in replacements:
                    return replacements[id(tensor)]
                return tensor.to(device, non_blocking=True)

            block._apply(move)
    return sum(size for size, _ in batches), readers


def residence(free, block_sizes, other, tokens, width, *, transfer_overlap, conservative):
    # Reserve projections, packed Q/K/V, VAE/allocator slack and transfer buffers.
    scratch = max(6 * GIB, tokens * width * 2 * (11 if conservative else 8) + 3 * GIB)
    transfer = max(block_sizes) * (2 if transfer_overlap else 1)
    budget = free - scratch - other
    if sum(block_sizes) <= budget:
        return len(block_sizes)
    budget -= transfer
    length = 0
    for size in block_sizes:
        if size > budget:
            break
        budget -= size
        length += 1
    return length
