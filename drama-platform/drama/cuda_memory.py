class CudaMemoryPhases:
    """Collect per-phase PyTorch allocator peaks in bytes on the primary GPU."""

    def __init__(self, cuda, device):
        self.cuda = cuda
        self.device = device
        self.phases = {}

    def begin(self, name):
        self.cuda.reset_peak_memory_stats(self.device)
        self.phases[name] = {"start_allocated": self.cuda.memory_allocated(self.device)}

    def end(self, name):
        self.phases[name].update(
            peak_allocated=self.cuda.max_memory_allocated(self.device),
            peak_reserved=self.cuda.max_memory_reserved(self.device),
            end_allocated=self.cuda.memory_allocated(self.device),
        )

    @property
    def peak(self):
        return max(phase["peak_allocated"] for phase in self.phases.values())


def resident_storage(module, device):
    """Count distinct parameter and buffer storage resident on a device."""
    allocations = {}
    for tensor in (*module.parameters(), *module.buffers()):
        if tensor.device != device or not tensor.numel():
            continue
        storage = tensor.untyped_storage()
        address = storage.data_ptr()
        dtype = str(tensor.dtype).removeprefix("torch.")
        if address not in allocations:
            allocations[address] = (dtype, storage.nbytes())
        elif allocations[address][0] != dtype:
            allocations[address] = ("mixed", storage.nbytes())
    by_dtype = {}
    for dtype, size in allocations.values():
        by_dtype[dtype] = by_dtype.get(dtype, 0) + size
    return by_dtype
