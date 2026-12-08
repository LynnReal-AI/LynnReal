"""Convert a Qwen-authored humanoid design to reusable low-poly geometry."""
from .stage3d import SHAPES, json_object, number

RATIOS = {
    "height_m": (.65, 2.8),
    "head_fraction": (.105, .28),
    "shoulder_fraction": (.16, .34),
    "hip_fraction": (.14, .32),
    "leg_fraction": (.32, .56),
    "arm_fraction": (.24, .40),
}
COLORS = ("face", "hair", "outerwear", "trousers", "shoes")
STYLES = {
    "form": ("angular", "rounded", "mechanical"),
    "hair_length": ("none", "short", "shoulder", "long"),
    "headwear": ("none", "hood", "helmet"),
    "garment": ("top", "coat", "robe", "armor"),
}


def humanoid_schema():
    color = {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"}
    return json_object(
        {key: {"type": "number", "minimum": lo, "maximum": hi} for key, (lo, hi) in RATIOS.items()}
        | {key: color for key in COLORS}
        | {key: {"enum": list(options)} for key, options in STYLES.items()}
    )


def humanoid_parts(data):
    import re

    dimensions = {key: number(data[key], key, lo, hi) for key, (lo, hi) in RATIOS.items()}
    if any(data[key] not in choices for key, choices in STYLES.items()):
        raise ValueError("Choose permitted construction styles")
    if any(not re.fullmatch(r"#[0-9a-fA-F]{6}", data[key]) for key in COLORS):
        raise ValueError("Give a hex surface color for each body region")
    h = dimensions["height_m"]
    head = h * dimensions["head_fraction"]
    shoulder = h * dimensions["shoulder_fraction"]
    pelvis = h * dimensions["hip_fraction"]
    hip = h * dimensions["leg_fraction"]
    neck = h - head
    if neck - hip < .18 * h:
        raise ValueError("The authored head and legs leave too little height for the torso")
    form, hair, headwear, garment = (data[key] for key in ("form", "hair_length", "headwear", "garment"))
    body_shape = "sphere" if form == "rounded" else "box"
    head_shape = "box" if form == "mechanical" else "sphere"
    limb_shape = "box" if form != "rounded" else "sphere"
    parts = []

    def add(shape, color, center, size):
        assert shape in SHAPES
        parts.append({"shape": shape, "color": data[color], "at": list(center),
                      "size": list(size), "rotate": [0, 0, 0]})

    head_z = h - head / 2
    add(head_shape, "face", (0, -.008 * h, head_z), (.78 * head, .72 * head, head))
    add("cylinder", "face", (0, 0, neck - .008 * h), (.46 * head, .45 * head, .055 * h))
    if headwear == "helmet":
        add(head_shape, "outerwear", (0, .015 * h, head_z + .02 * h), (.89 * head, .82 * head, .86 * head))
    elif hair == "short":
        add("sphere", "hair", (0, .042 * head, head_z + .27 * head), (.83 * head, .76 * head, .53 * head))
    elif hair in {"shoulder", "long"}:
        length = (.95 if hair == "shoulder" else 1.45) * head
        add("sphere", "hair", (0, .27 * head, h - length * .49), (.87 * head, .55 * head, length))
        add("sphere", "hair", (0, 0, head_z + .32 * head), (.84 * head, .77 * head, .43 * head))
    if headwear == "hood":
        add("sphere", "outerwear", (0, .28 * head, head_z + .04 * head), (.95 * head, .45 * head, .97 * head))

    torso = neck - hip
    garment_depth = (.13 if garment == "armor" else .115) * h
    extension = {"top": .02, "coat": .07, "robe": .15, "armor": .04}[garment] * h
    add(body_shape, "outerwear", (0, 0, hip + (torso - extension) / 2),
        (.93 * shoulder, garment_depth, torso + extension))
    add(body_shape, "trousers", (0, 0, hip - .028 * h), (pelvis, .10 * h, .12 * h))

    sole = .046 * h
    leg_length = hip - sole
    arm = min(h * dimensions["arm_fraction"], neck - .20 * h)
    arm_top = neck - .045 * h
    for side in (-1, 1):
        x_foot = side * pelvis * .265
        x_arm = side * shoulder * .53
        add(limb_shape, "trousers", (x_foot, 0, sole + leg_length / 2),
            (pelvis * .44, .080 * h, leg_length * 1.04))
        add(body_shape, "shoes", (x_foot, -.027 * h, sole / 2),
            (pelvis * .46, .145 * h, sole))
        add(limb_shape, "outerwear", (x_arm, 0, arm_top - arm * .455),
            (.068 * h, .074 * h, arm * .91))
        add(head_shape, "face", (x_arm, -.008 * h, arm_top - arm * .96),
            (.047 * h, .056 * h, .048 * h))
    return parts
