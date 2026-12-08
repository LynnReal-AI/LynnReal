# H3 prompt formats

Use H3 field names verbatim. Write a physical, time-ordered description of
what the viewer sees and hears. When rewriting the user's scene, preserve
dialogue, on-screen words, explicit shot times, and subject identity.

## Text and keyframe generation

Use `integrated_multimodal_description`, `overall_soundscape`, and
`non_diegetic_music` in that order. Use `[Shot 1]`, `[Shot 2]`, and so on
when the user needs multiple shots. Give each shot its framing, visible action,
and camera behavior. Write `N/A` for intentionally absent sound or music.

For TI2V, place the opening anchor before the scene fields and describe action
that develops from it. The anchor line is
`For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.`
For paired keyframes, add the corresponding anchor for `<Picture 2>` with the
final shot number and its last frame time, `(frames - 1) / 24` seconds at 24 fps.
Describe how the final visible state reaches that image.

```text
integrated_multimodal_description:
[Shot 1] A fixed medium shot of a potter centering wet clay. The rim gradually rises as both hands guide it.

overall_soundscape:
The wheel hums softly. Wet clay rubs against the potter's fingers in the quiet workshop.

non_diegetic_music:
N/A
```

## Visual, sound, and structure references

Use `subject_definitions`, `summary`, `retention_analysis`,
`detailed_description`, `overall_soundscape`, and `non_diegetic_music` in
that order. Number each modality independently from one in the order supplied
to the launcher. For one appearance image, one pose video, and one audio clip,
the labels are `<Picture 1>`, `<Video 1>`, and `<Audio 1>`.
Use `<Subject 1>` consistently for a defined subject across shots.

Give each reference a concrete role. An appearance image supplies identity or
materials. A frame-aligned guide supplies the timing, geometry, and contacts of
the motion. An audio reference can supply the voice or sound requested by the
user. State which traits are retained and what changes. For pose and mesh
guides, describe the finished scene and the intended motion without asking the
model to show the guide lines or render the gray input material.

```text
subject_definitions:
<Subject 1> is the person in <Picture 1>. <Video 1> supplies the hand motion on the table.

summary:
<Subject 1> folds paper at a wooden worktable.

retention_analysis:
Retain the hands and sleeves from <Picture 1>. Follow the wrist path, grasp and fold timing of <Video 1>.

detailed_description:
[Shot 1] In a fixed overhead shot, the left hand holds the paper down while the right hand folds the corner and presses the crease flat.

overall_soundscape:
N/A

non_diegetic_music:
N/A
```
