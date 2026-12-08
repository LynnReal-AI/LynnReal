"""Render full diffusion frames from a Qwen-authored scene and a selectable look."""

from functools import partial
import gc
import hashlib
from itertools import accumulate
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic

from .scene_program import FPS, save


STYLE = {
    '3d': (
        'Polished 3D rendering. Physically shaded surfaces, '
        'fine material detail, natural motion and grounded contact shadows.'
    ),
    'realistic': (
        'Photoreal live-action footage with a physical set and practical film lighting. '
        'Natural exposure and reflections, fine surface detail and restrained 35mm film grain.'
    ),
    'anime': (
        'Animated illustration. Use cohesive color and line work, expressive motion, '
        'and the animation medium described in the story.'
    ),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def shot_prompt(world, shot, visual_style, visible, beat, profile, direction=None):
    direction = direction or {}
    entities = ', '.join(world['entities'][key]['description'] for key in visible)
    context = profile.get('render_context', world['look'])
    audio = profile.get('soundscape', 'Continuous scene ambience and synchronized sounds from visible actions.')
    camera = direction.get('camera')
    identity = direction.get('identity', '')
    composition = ('Use the camera and framing of <Video 1> from the very first frame. '
                   + f'Keep this {camera["scale"]} shot from a {camera["angle"]} viewpoint. '
                   'Use <Picture 1> for surfaces, character design and color only. '
                   'Hold the planned composition for the entire shot.' if camera else
                   'Keep the existing perspective until the end of this single shot.')
    if camera and shot.get('purpose') == 'insert' and all(world['entities'][key]['kind'] == 'prop' for key in shot['focus']):
        composition += (' Frame the prop from the first frame as a tight tabletop detail. Keep the full figures '
                        'outside the composition. Show forearms at the frame edge when visible in <Video 1>.')
    return (
        'subject_definitions:\n'
        '<Picture 1> provides the finished appearance, character designs, material palette and fixed set. '
        f'{identity}<Video 1> is a frame-aligned gray motion and camera guide.\n\n'
        f'summary:\n[reference generation] Render the complete finished shot. {context} {visual_style}\n\n'
        'retention_analysis:\nUse the fixed landmarks and their materials from <Picture 1>. '
        'Retain the identity, colors, scale and silhouettes of the named cast and props. '
        '<Video 1> sets the camera, visible objects, physical stations, motion timing, contact and occlusion for this shot. '
        'Each moving guide actor maps to exactly one finished character. Render the established materials and costume colors '
        'over all guide surfaces, with finished background and lighting in the selected medium. '
        f'{composition} Additional assets stay outside the frame.\n\n'
        f'detailed_description:\n[Shot 1] {shot["action"]} '
        f'Visible entities: {entities or "Use the camera crop in the guide."} '
        f'Complete the physical beat at normal speed and show this visible result: {beat["result"]} '
        f'{direction.get("visual", "")} '
        'Detailed surfaces consistent with the selected visual medium. No visual labels.\n\n'
        f'overall_soundscape:\n{audio} {direction.get("audio", "")}\n\n'
        'non_diegetic_music:\nN/A'
    )


def inspect(ffprobe, video):
    return json.loads(subprocess.check_output(
        [ffprobe, '-v', 'error', '-show_entries',
         'stream=codec_name,codec_type,width,height,nb_frames,avg_frame_rate,duration,start_time',
         '-of', 'json', str(video)], timeout=30))['streams']


def export(ffmpeg, ffprobe, takes, target, width, height, *, framing=None):
    with TemporaryDirectory(dir=target.parent, prefix='.assemble-') as temporary:
        work = Path(temporary)
        files, filters, order = [], [], []
        expected = sum(frames for _, frames in takes)
        for i, (path, frames) in enumerate(takes):
            tracks = {item['codec_type']: item for item in inspect(ffprobe, path)}
            stream = tracks['video']
            if (int(stream['nb_frames']), stream['width'], stream['height'], stream['avg_frame_rate']) != (
                    frames, width, height, '24/1'):
                raise ValueError(f'{path.name} has an invalid diffusion timeline')
            if 'audio' not in tracks:
                raise ValueError(f'{path.name} has no generated audiovisual track')
            files.extend(['-threads', '1', '-i', str(path)])
            seconds = frames / FPS
            audio_samples = round(seconds * 32000)
            crop = (framing or {}).get(i)
            scale = (f'crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]},scale={width}:{height},' if crop else '')
            filters.append(f'[{i}:v]{scale}setpts=PTS-STARTPTS[v{i}]')
            filters.append(f'[{i}:a]aresample=32000,apad,atrim=end_sample={audio_samples},asetpts=N/SR/TB,'
                           f'afade=in:ns=800,afade=out:ss={audio_samples - 800}:ns=800[a{i}]')
            order.append(f'[v{i}][a{i}]')
        filters.append(''.join(order) + f'concat=n={len(takes)}:v=1:a=1[video][audio]')
        pending = work / 'film.mp4'
        subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-filter_complex_threads', '2',
                        *files, '-filter_complex', ';'.join(filters), '-map', '[video]', '-map', '[audio]',
                        '-c:v', 'libx264', '-crf', '16', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
                        '-threads', '3', '-fps_mode', 'cfr', '-r', '24', '-c:a', 'aac', '-b:a', '160k',
                        '-movflags', '+faststart', str(pending)], check=True, timeout=150)
        tracks = {item['codec_type']: item for item in inspect(ffprobe, pending)}
        if int(tracks['video']['nb_frames']) != expected or any(
                abs(float(stream['duration']) - expected / FPS) > .042 for stream in tracks.values()):
            raise ValueError('Final video and sound must match the shared timeline')
        subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-xerror', '-threads', '1', '-i',
                        str(pending), '-map', '0:v:0', '-map', '0:a:0', '-f', 'null', '-'],
                       check=True, timeout=90)
        pending.replace(target)
        return tracks


def inference_attention(runtime, torch, device):
    import diffusers.models.attention_dispatch as dispatch
    from torch.nn.attention import SDPBackend, sdpa_kernel

    candidates = ['_flash_3', '_native_flash'] if torch.cuda.get_device_capability(device)[0] == 9 else ['_native_flash']
    failures = []
    generator = torch.Generator(device=device).manual_seed(2718)
    original = dispatch._wrapped_flash_attn_3
    for backend in candidates:
        try:
            if backend == '_flash_3':
                if not callable(getattr(dispatch, 'flash_attn_3_func', None)):
                    raise RuntimeError('FA3 is unavailable')
                dispatch._wrapped_flash_attn_3 = runtime._fa3_forward
            errors = {}
            with torch.inference_mode():
                for channels in (96, 128):
                    q, k, v = [torch.randn((1, length, 4, channels), generator=generator,
                                           dtype=torch.bfloat16, device=device) for length in (131, 127, 127)]
                    with sdpa_kernel(SDPBackend.MATH):
                        expected = torch.nn.functional.scaled_dot_product_attention(
                            *(item.transpose(1, 2).float() for item in (q, k, v))).transpose(1, 2)
                    actual = dispatch.dispatch_attention_fn(q, k, v, dropout_p=0.0, is_causal=False, backend=backend)
                    error = float((actual.float() - expected).norm() / expected.norm())
                    if not error < .02:
                        raise ValueError(f'Forward attention head dimension {channels} differs by {error:g}')
                    errors[channels] = error
            return backend, {'backend': backend, 'relative_forward_errors': errors, 'failures': failures}
        except (RuntimeError, TypeError, ValueError) as error:
            dispatch._wrapped_flash_attn_3 = original
            if isinstance(error, torch.cuda.OutOfMemoryError):
                raise
            failures.append(f'{backend}: {error}')
    raise RuntimeError(f'No validated forward-only attention kernel: {failures}')


def load_dit(pipeline, base, recipe, adapter, rank, configure, residents, backend, torch, device):
    from accelerate import cpu_offload
    from solarwm.backends.minimax_h3.optional import load_transformer

    if recipe['backend'] != 'standard':
        raise ValueError('This production harness expects the standard Omni 2 DiT with its eight-step adapter')
    runtime = pipeline.runtime
    torch.manual_seed(42)
    torch.cuda.manual_seed_all(42)
    modules = load_transformer(dict(checkpoint_path=str(base), torch_dtype='bfloat16',
                                    attention_backend=backend, local_files_only=True), device='cpu')
    role = runtime.prepare_inference_role(modules.transformer, rank, torch.device('cpu'), False)
    if configure:
        configure(role)
    elif adapter is not None:
        pipeline.load_adapter(role, adapter, torch)
    model = role['model'].to('cpu')
    blocks = runtime.find_training_recompute_blocks(model)
    if len(blocks) != 50:
        raise ValueError('Unexpected Omni 2 DiT block count')
    core = next(unit for unit in model.modules() if isinstance(unit, runtime.h3.MiniMaxH3Transformer3DModel))
    for name, child in core.named_children():
        if name != 'transformer_blocks':
            child.to(device)
    for i, block in enumerate(blocks):
        block.set_training_feed_forward_chunking(runtime.CHUNK_TOKENS, runtime.CHUNK_THRESHOLD)
        block._training_ff_assembly = 'split_cat'
        block._training_adaln_lookup = 'index_select'
        if i < residents:
            block.to(device)
        else:
            cpu_offload(block, execution_device=device, preload_module_classes=[type(block).__name__])
    return model


def conditioned_take(path, prepare, inputs, base, runtime, device, shared, torch):
    from diffusers.modular_pipelines.minimax_h3.packing import MiniMaxH3PackedSequence

    if path.exists():
        saved = torch.load(path, map_location='cpu', weights_only=True, mmap=True)
        if saved.get('inputs') == inputs:
            entry = saved['entry']
            entry['layout'] = MiniMaxH3PackedSequence(**entry['layout'])
            return entry, tuple(saved['crop']), saved['record']
    record = dict(inputs)
    entry, crop = prepare(record, base, runtime, device, shared=shared)
    entry = {key: value.cpu() if isinstance(value, torch.Tensor) else value for key, value in entry.items()}
    packed = {**entry, 'layout': vars(entry['layout'])}
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        pending = Path(temporary.name)
    try:
        torch.save({'inputs': inputs, 'entry': packed, 'crop': crop, 'record': record}, pending)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
    return entry, crop, record


def prepare_shot(references, prompt, record, base, runtime, device, *, shared):
    from conditioning import prepare_entry

    return prepare_entry('mixed', references, prompt, record, base, runtime, device, shared=shared)


def make_appearance(world, brief, visual_style, output, package, base, recipe, adapter, rank,
                    configure, residents, backend, pipeline, torch, device, ffmpeg, width, height, seed, *, keep_model):
    """Generate a finished visual reference before staging it with each mesh guide."""
    with TemporaryDirectory(dir=output.parent, prefix='.appearance-') as folder:
        folder = Path(folder)
        cache = folder / 'text'
        cast = ', '.join(entity['description'] for entity in world['entities'].values())
        prompt = (
            f'summary:\nVisual reference for one coherent set. {world["look"]} {visual_style}\n\n'
            f'integrated_multimodal_description:\n[Shot 1] A locked wide establishing view. {brief} '
            f'Show this inventory only, once each: {cast}. Show the finished materials, full-color wardrobe '
            'and physical landmarks in their opening positions. Keep clear space between bodies and furnishings. '
            'Natural lighting and clean edges.\n\noverall_soundscape:\nSoft room tone.\n\nnon_diegetic_music:\nN/A'
        )
        record = dict(model=package.name, task='t2v', seed=seed, frames=48, fps='24',
                      resolution=[width, height], references=[],
                      forwards=recipe['steps'], second_pass_steps=0, video_shift=recipe['video_shift'],
                      audio_shift=recipe['audio_shift'], anyflow_gate=recipe['anyflow_gate'], with_audio=False,
                      prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
        entry, crop = pipeline.text_entry(record, prompt, cache, base, pipeline.runtime, torch)
        model = load_dit(pipeline, base, recipe, adapter, rank, configure,
                         residents, backend, torch, device)
        pixels, audio = pipeline.run_euler('t2v', model, entry, record, device, pipeline.runtime, torch)
        if not keep_model:
            model = None
            gc.collect()
            torch.cuda.empty_cache()
        clip = folder / 'appearance.mp4'
        pipeline.decode_sample(clip, pixels, audio, entry, crop, record, base, device, tile=True, pixel_block=24)
        image = folder / 'master.png'
        subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-ss', '0.5', '-i', str(clip),
                        '-frames:v', '1', '-threads', '1', str(image)], check=True, timeout=30)
        image.replace(output)
    return model


def sample(args, ffmpeg, ffprobe, report):
    os.environ.setdefault('HF_HUB_OFFLINE', '1')
    os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')
    sys.path.insert(0, str(getattr(args, 'code', args.release.resolve() / 'model')))
    import torch
    import pipeline
    from conditioning import Reference, validate_media

    run = args.run.resolve()
    world = json.loads((run / 'world.json').read_text())
    structure = run / 'structure'
    receipt = json.loads((structure / 'ready.json').read_text())
    receipts = ('qwen-layout-metrics.json', 'qwen-metrics.json')
    if (receipt['program'] != world['program_sha256'] or digest(run / 'scene.py') != receipt['program']
            or not all(json.loads((run / name).read_text()).get('adapter_verified') for name in receipts)):
        raise ValueError('Expected verified structure from the Qwen-owned world')
    beats = json.loads((run / 'beat-verification.json').read_text())
    profile_path = run / 'production.json'
    profile = json.loads(profile_path.read_text()) if profile_path.is_file() else {}
    direction_path = run / 'qwen-render-direction.json'
    directions = json.loads(direction_path.read_text()) if direction_path.is_file() else {}
    if directions and (directions.get('program') != receipt['program']
                       or not directions['metrics'].get('adapter_verified')):
        raise ValueError('Render direction must refer to the verified world and Qwen adapter')
    output = run / 'renders' / args.style
    output.mkdir(parents=True, exist_ok=True)
    default_appearance = run / 'appearance' / args.style / 'master.png'
    visual_style = args.custom_style if args.style == 'custom' else STYLE[args.style]
    if torch.cuda.device_count() != 1:
        raise ValueError('Select one assigned GPU for this native batch')
    torch.set_num_threads(4)
    device = torch.device('cuda', 0)
    torch.cuda.set_device(device)

    if base_bundle := getattr(args, 'base', None):
        pipeline.RELEASE = base_bundle.parent
    package, base, recipe, adapter, rank = pipeline.verify_model(args.release / args.model)
    runtime = pipeline.runtime
    runtime.WEIGHTS = base
    runtime.load_runtime()
    backend, attention = inference_attention(runtime, torch, device)
    save(output / 'attention.json', attention)
    print(f'Validated forward-only attention: {backend}', flush=True)
    from projection_precision import configure_projections, projection_configuration

    effective_rank, shards = projection_configuration(package, recipe['projection_state'], rank)
    configure = partial(configure_projections, adapter=adapter, rank=effective_rank, files=shards)
    started = monotonic()
    width, height = args.width, args.height
    shots = world['shots']
    if 'available_shots' in receipt and not {shot['id'] for shot in shots} <= set(receipt['available_shots']):
        raise ValueError('The requested shots need frame-aligned guides from detailed_structure.py')
    model = None
    if args.reference:
        default_appearance = args.reference
    elif not default_appearance.is_file():
        report('mesh_appearance')
        default_appearance.parent.mkdir(parents=True, exist_ok=True)
        keep_model = torch.cuda.get_device_properties(device).total_memory >= 100 * 2**30
        model = make_appearance(world, args.brief, visual_style, default_appearance, package, base, recipe, adapter,
                                effective_rank, configure, args.resident_blocks, backend, pipeline, torch,
                                device, ffmpeg, width, height, args.seed, keep_model=keep_model)
        gc.collect()
        torch.cuda.empty_cache()
    prepared, takes, sources = [], [], {}
    shared = {}
    positions = {shot['id']: index for index, shot in enumerate(world['shots'])}
    coverage_path = structure / 'camera-coverage.json'
    shot_views = json.loads(coverage_path.read_text())['views'] if coverage_path.is_file() else {}
    catalog_path = default_appearance.with_name('entity-boxes.json')
    catalog = json.loads(catalog_path.read_text()) if catalog_path.is_file() else None
    if catalog and (catalog['picture_sha256'] != digest(default_appearance) or not catalog['metrics']['adapter_verified']):
        raise ValueError('The appearance asset index belongs to a different reference image')
    for index, shot in enumerate(shots):
        name = shot['id']
        folder = output / name
        folder.mkdir(exist_ok=True)
        guide = structure / name / 'guide.mp4'
        clip = folder / 'video.mp4'
        appearance = default_appearance
        camera = shot_views.get(name)
        if camera and catalog:
            from .shot_references import shot_reference

            appearance = shot_reference(default_appearance, catalog, shot, camera['scale'], folder/'look.png')
        if not appearance.is_file():
            raise FileNotFoundError(appearance)
        take = (clip, shot['frames'])
        takes.append(take)
        observed = json.loads((structure / name / 'visibility.json').read_text())['summary']
        visible = [key for key, data in observed.items() if data['visible_frames'] > 8]
        direction = {**directions.get('shots', {}).get(name, {}), 'camera': camera}
        portraits = {}
        if catalog and camera and camera['scale'] in {'medium', 'close'}:
            from .shot_references import identity_reference

            missing = [key for key in visible if key not in shot['focus']
                       and key in catalog['boxes'] and world['entities'][key]['kind'] == 'robot'
                       and observed[key]['pixel_area_max'] >= 120]
            portraits = {key: identity_reference(default_appearance, catalog, key, folder/f'identity-{key}.png')
                         for key in missing}
            direction['identity'] = ''.join(
                f'<Picture {index}> supplies the identity of {world["entities"][key]["description"]}. '
                for index, key in enumerate(portraits, 2))
        prompt = shot_prompt(world, shot, visual_style, visible, beats[name]['beat'], profile, direction)
        (folder / 'prompt.txt').write_text(prompt + '\n')
        references = [Reference('image', path) for path in (appearance, *portraits.values())]
        references.append(Reference('aligned-video', guide))
        record = {
            'model': package.name, 'task': 'mixed', 'style': args.style,
            'frames': shot['frames'], 'resolution': [width, height], 'fps': '24',
            'references': validate_media('mixed', references), 'forwards': recipe['steps'],
            'second_pass_steps': 0, 'video_shift': recipe['video_shift'], 'audio_shift': recipe['audio_shift'],
            'anyflow_gate': recipe['anyflow_gate'], 'seed': (args.seed + positions[name]) % 2**32, 'with_audio': True,
            'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
            'structure_sha256': digest(guide), 'appearance_sha256': digest(appearance),
            'source': 'full_dit_decode', 'program_sha256': world['program_sha256'],
            'exact_projections': True, 'attention_backend': backend,
        }
        if portraits:
            record['identity_sha256'] = {name: digest(path) for name, path in portraits.items()}
        if camera:
            record['camera'] = camera
        provenance = folder / 'take.json'
        if clip.is_file() and provenance.is_file():
            old = json.loads(provenance.read_text())
            if old.get('inputs') == record and old.get('sha256') == digest(clip):
                print(f'{name}: verified existing diffusion take', flush=True)
                sources[name] = old
                continue
        report('mesh_encode', index, len(shots))
        provenance.unlink(missing_ok=True)
        cache = folder / '.conditioned.pt'
        encode = partial(prepare_shot, references, prompt)
        entry, crop, sampling = conditioned_take(cache, encode, record, base, runtime, device, shared, torch)
        prepared.append((name, clip, cache, encode, record))
        print(f'{name}: prepared {entry["sequence_length"]} layout rows', flush=True)
        del entry, crop, sampling
    shared.clear()
    gc.collect()
    torch.cuda.empty_cache()

    if prepared:
        if model is None:
            report('mesh_load')
            model = load_dit(pipeline, base, recipe, adapter, effective_rank, configure,
                             args.resident_blocks, backend, torch, device)
        for name, clip, cache, encode, inputs in prepared:
            report('mesh_sample', len(sources), len(shots))
            entry, crop, record = conditioned_take(cache, encode, inputs, base, runtime, device, {}, torch)
            start = monotonic()
            pixels, audio = pipeline.run_euler('mixed', model, entry, record, device, runtime, torch)
            record['denoise_seconds'] = round(monotonic() - start, 3)
            pipeline.decode_sample(clip, pixels, audio, entry, crop, record, base, device, tile=True,
                                   pixel_block=24)
            del entry, pixels, audio
            torch.cuda.empty_cache()
            result = {'inputs': inputs, 'sha256': digest(clip), 'source': 'full_dit_decode',
                      'denoise_seconds': record['denoise_seconds']}
            save(clip.with_name('take.json'), result)
            clip.with_name('.conditioned.pt').unlink(missing_ok=True)
            sources[name] = result
            report('mesh_sample', len(sources), len(shots))
        del model
        torch.cuda.empty_cache()

    report('mesh_assembly', len(shots), len(shots))
    target = output / 'final.mp4'
    tracks = export(ffmpeg, ffprobe, takes, target, width, height)
    verification = {
        'style': args.style, 'media': tracks, 'sha256': digest(target),
        'shots': len(shots), 'elapsed_seconds': round(monotonic() - started, 2),
        'program_sha256': world['program_sha256'], 'diffusion_takes': sources,
        'cut_frames': list(accumulate(shot['frames'] for shot in shots[:-1])),
        'total_frames': world['frames'],
    }
    if shot_views:
        from .shot_coverage import decoded_cut_review

        verification['decoded_cuts'] = decoded_cut_review(ffmpeg, takes)
    save(output / 'verification.json', verification)
    print(target, flush=True)
    return target
