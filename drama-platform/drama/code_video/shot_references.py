"""Use the director's asset boxes to present local appearance at each camera scale."""

import hashlib
import json

from PIL import Image

from .detailed_author import program_text
from .scene_program import save


REFERENCE_FRACTIONS = {'wide': 1., 'medium': .72, 'close': .49, 'detail': .31}


def picture_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def locate_assets(model, world, picture, output):
    entities = {name: item['description'] for name, item in world['entities'].items()}
    coordinates = ('left', 'top', 'right', 'bottom')
    messages = [{'role': 'system', 'content': (
        'Locate the visible named objects in the image for a cinematographer. Omit objects that you cannot identify. '
        'Coordinates are integers normalized from 0 to 1000, origin at top left. Include the whole visible object in '
        'its box. Distinguish small story props from furniture and hands. Return one JSON object keyed by asset ID. '
        'Each value is an object with left, top, right and bottom.'
    )}, {'role': 'user', 'content': [{'type': 'image', 'image': str(picture.resolve())},
                                    {'type': 'text', 'text': json.dumps(entities, ensure_ascii=False)}]}]
    for _ in range(2):
        reply, metrics = model({'messages': messages, 'max_tokens': 700})
        if not metrics.get('adapter_verified'):
            raise ValueError('Asset placement requires the verified Qwen adapter')
        try:
            boxes = json.loads(program_text(reply['text']))
        except ValueError:
            continue
        if isinstance(boxes, dict) and boxes.keys() <= entities.keys() and all(
            isinstance(row, dict) and all(type(row.get(key)) is int and 0 <= row[key] <= 1000 for key in coordinates)
            and row['left'] < row['right'] and row['top'] < row['bottom'] for row in boxes.values()
        ):
            save(output, {'picture_sha256': picture_digest(picture), 'boxes': boxes, 'metrics': metrics})
            return
    save(output, {'picture_sha256': picture_digest(picture), 'boxes': {}, 'metrics': metrics})


def shot_reference(picture, catalog, shot, scale, output):
    if scale == 'wide' or not catalog['boxes'].keys() >= set(shot['focus']):
        return picture
    entries = [catalog['boxes'][name] for name in shot['focus']]
    with Image.open(picture) as source:
        width, height = source.size
        x0 = width * min(row['left'] for row in entries) / 1000
        x1 = width * max(row['right'] for row in entries) / 1000
        y0 = height * min(row['top'] for row in entries) / 1000
        y1 = height * max(row['bottom'] for row in entries) / 1000
        crop_width = min(width, max(width * REFERENCE_FRACTIONS[scale], (x1-x0) * 1.22,
                                     (y1-y0) * 1.22 * width/height))
        crop_height = crop_width * height/width
        left = max(0, min(width-crop_width, (x0+x1-crop_width)/2))
        top = max(0, min(height-crop_height, (y0+y1-crop_height)/2))
        source.crop((round(left), round(top), round(left+crop_width), round(top+crop_height))).convert('RGB').save(output)
    return output


def identity_reference(picture, catalog, asset, output):
    box = catalog['boxes'][asset]
    with Image.open(picture) as source:
        width, height = source.size
        source.crop((int(width * max(0, box['left']-25)/1000), int(height * max(0, box['top']-25)/1000),
                     int(width * min(1000, box['right']+25)/1000),
                     int(height * min(1000, box['bottom']+25)/1000))).convert('RGB').save(output)
    return output
