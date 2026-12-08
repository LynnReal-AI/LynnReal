"""Execute the Qwen scene program into calibrated gray controls and instance receipts."""

from hashlib import sha256
import json
from tempfile import TemporaryDirectory
from pathlib import Path

from .data_pipeline import encode_frames, run_blender, shot_audit
from .scene_program import save
from .shot_coverage import validate_coverage


def controls(blender, ffmpeg, run, report):
    world_path = run / 'world.json'
    world = json.loads(world_path.read_text())
    profile_path = run / 'production.json'
    profile = json.loads(profile_path.read_text()) if profile_path.is_file() else {'coverage': False}
    model_records = ('qwen-layout-metrics.json', 'qwen-metrics.json')
    if (sha256((run / 'scene.py').read_bytes()).hexdigest() != world['program_sha256']
            or not all(json.loads((run / name).read_text()).get('adapter_verified') for name in model_records)):
        raise ValueError('A verified Qwen-authored timeline is required for this render')
    out = run / 'structure'
    out.mkdir(exist_ok=True)
    shots = world['shots']
    renderer = sha256(Path(__file__).with_name('render_stage.py').read_bytes()).hexdigest()
    receipt = out / 'ready.json'
    available = set()
    if receipt.is_file():
        existing = json.loads(receipt.read_text())
        if existing['program'] != world['program_sha256']:
            raise ValueError('The stage differs from the currently authored world')
        if existing.get('renderer') == renderer:
            available = {name for name in existing['available_shots']
                         if all((out / name / file).is_file() for file in ('opening.png', 'guide.mp4', 'visibility.json'))}
    pending = [(index, shot) for index, shot in enumerate(shots) if shot['id'] not in available]
    report('mesh_guides', len(available), len(shots))
    for start in range(0, len(pending), 3):
        batch = pending[start:start+3]
        with TemporaryDirectory(prefix='detailed-stage-') as directory:
            work = Path(directory)
            run_blender(blender, world_path, work, 'structure', 432, 'BLENDER_WORKBENCH',
                        run / 'structure.log', shot=[index for index, _ in batch])
            cameras = json.loads((work / 'cameras.json').read_text())
            measured = {**world, 'shots': [cameras[shot['id']]['shot'] for shot in world['shots']]}
            save(out / 'camera-coverage.json', validate_coverage(measured))
            for _, shot in batch:
                name = shot['id']
                source = work / name
                target = out / name
                target.mkdir(exist_ok=True)
                (target / 'opening.png').write_bytes((source / 'guide' / '0000.png').read_bytes())
                encode_frames(ffmpeg, source / 'guide', target / 'guide.mp4')
                prop_visibility = 4 if profile.get('coverage') and shot.get('purpose') != 'insert' else 13
                shot_audit(source / 'labels', world, shot, target, prop_visibility=prop_visibility)
                available.add(name)
                print(f'{name}: verified {shot["frames"]} frame-aligned 3D inputs', flush=True)
            save(out / 'cameras.json', cameras)
        save(receipt, {'program': world['program_sha256'], 'shots': len(world['shots']),
                       'width': 768, 'height': 432, 'frames': world['frames'], 'renderer': renderer,
                       'available_shots': sorted(available)})
        report('mesh_guides', len(available), len(shots))
    if pending or not (out / 'world.blend').is_file():
        with TemporaryDirectory(dir=out, prefix='.project-') as directory:
            work = Path(directory)
            run_blender(blender, world_path, work, 'project', 432, 'BLENDER_WORKBENCH', run / 'structure.log')
            (work / 'world.blend').replace(out / 'world.blend')
