"""Compile explicit visual actions into existing, bounded renderer primitives.
No network calls. Unsupported actions remain unsupported, rather than counting a still as motion.
"""
from copy import deepcopy
import hashlib
import json
import re

# These are *schematic material streams*, not an arbitrary object animation engine.
MATERIALS = {
    'water': ('macro', '#73cdec'), 'air': ('sky', '#b7ddec'),
    'wind': ('sky', '#b7ddec'), 'current': ('macro', '#73cdec'),
    'sediment': ('macro', '#d3a978'), 'particles': ('macro', '#b8e5f1'),
    'dust': ('macro', '#d3b485'), 'sand': ('macro', '#d3a978'),
    'smoke': ('sky', '#adb8c2'), 'gas': ('macro', '#b7ddec'),
    'vapor': ('macro', '#b7ddec'), 'rain': ('sky', '#a8d9eb'),
    'snow': ('sky', '#e0edf5'), 'debris': ('macro', '#c0a68b'),
    'blood': ('macro', '#df6262'), 'pollen': ('macro', '#e3c76b'),
    'ash': ('sky', '#adb8c2'), 'sparks': ('macro', '#ffbc70'),
}
PATHS = {
    'up': [[.35,.66],[.48,.48],[.61,.30]],
    'down': [[.35,.30],[.48,.48],[.61,.66]],
    'left': [[.81,.48],[.50,.50],[.19,.48]],
    'right': [[.19,.48],[.50,.50],[.81,.48]],
}
GUIDE = (
    'Separate animation from spoken narration. Every scene has an animation object: '
    'kind=material-flow for a schematic stream of a named material, kind=existing-process for an '
    'existing specialized procedural effect, or kind=none if no supported action fits. '
    'For material-flow choose subject from: ' + ', '.join(MATERIALS) + '. '
    'Direction is up/down/left/right. Use a real action supported by the scene; do not invent movement. '
    'For existing-process use direction=none and a short concrete description of the actual action. '
    'Examples of supported specialized effects: a ship sails, a person walks along a mountain trail, '
    'a lake freezes from the surface down, gears turn, pulley lifts, water evaporates from a puddle, '
    'light refracts through a lens. These are not arbitrary object animations. '
    'For none use subject=none, direction=none, action=none. Do not label camera motion as subject motion. '
    'The action is visual direction, not text to be spoken. Prefer meaningful motion on at least four scenes.'
)


def spec_schema(deps):
    return deps.object_schema({
        'kind': {'enum': ['none','material-flow','existing-process']},
        'subject': deps.text_schema(60),
        'direction': {'enum': ['none',*PATHS]},
        'action': deps.text_schema(220),
    })


def normalize_spec(value):
    if not isinstance(value, dict) or set(value) != {'kind','subject','direction','action'}:
        raise ValueError('Animation needs kind, subject, direction and action')
    if not all(isinstance(v, str) for v in value.values()):
        raise ValueError('Animation fields must be strings')
    out = {k: ' '.join(v.split()) for k,v in value.items()}
    out['kind'] = out['kind'].lower(); out['subject'] = out['subject'].lower(); out['direction'] = out['direction'].lower()
    if not 1 <= len(out['subject']) <= 60 or not 1 <= len(out['action']) <= 220:
        raise ValueError('Animation field length is invalid')
    if out['kind'] == 'material-flow' and (out['subject'] not in MATERIALS or out['direction'] not in PATHS):
        raise ValueError('Unsupported material or direction')
    if out['kind'] == 'existing-process' and out['direction'] != 'none':
        raise ValueError('Specialized process direction belongs in its action')
    if out['kind'] == 'none':
        return {'kind':'none','subject':'none','direction':'none','action':'none'}
    if out['kind'] not in ('material-flow','existing-process'):
        raise ValueError('Unknown animation kind')
    return out


def subject_present(subject, text):
    aliases = {'vapor': r'vapou?r', 'current': r'currents?', 'particles': r'particles?', 'sparks': r'sparks?'}
    return bool(re.search(r'\b' + aliases.get(subject, re.escape(subject)) + r'\b', text, re.I))


def compile_spec(scene):
    from editorial import direct_process, terms, validate_process
    if 'animation' not in scene:
        return None
    spec = normalize_spec(scene['animation'])
    if spec['kind'] == 'none':
        return None
    line, image = scene['narration'], scene['image']
    context = line + ' ' + image + ' ' + scene['label']
    if spec['kind'] == 'existing-process':
        if not subject_present(spec['subject'], context) or not (terms(spec['action']) & terms(context)):
            return None
        direction = direct_process(spec['action'], scene['label'])
        if not direction:
            return None
        # Existing specialized effects may synchronize to particular spoken words.
        # Keep only those whose required cues actually occur in the original narration.
        def cues(value):
            if isinstance(value, dict):
                for k,v in value.items():
                    if isinstance(v,str) and k.lower().endswith('cue'):
                        yield v
                    else:
                        yield from cues(v)
            elif isinstance(value,list):
                for v in value:
                    yield from cues(v)
        if any(not re.search(r'\b'+re.escape(c)+r'\b',line,re.I) for c in cues(direction)):
            return None
        return direction
    subject = spec['subject']
    if not subject_present(subject, context) or not subject_present(subject, spec['action']):
        return None
    if not re.search(r'\b(?:flow\w*|mov\w*|drift\w*|ris\w*|sink\w*|fall\w*|travel\w*|reced\w*|stream\w*|blow\w*|sett\w*|spread\w*|rush\w*|pour\w*|circulat\w*|sweep\w*|descend\w*|ascend\w*|float\w*)\b', spec['action'], re.I):
        return None
    if re.search(r'\b(?:not|never|motionless|stationary)\b|\?',spec['action'],re.I):
        return None
    # An explicit visual brief may illustrate a hypothetical, but not a contradiction.
    # Reject directional contradictions that can be checked without interpreting prose.
    action = spec['action'].lower()
    vertical = ('up' if re.search(r'\b(?:ris\w*|ascend\w*|upwards?)\b',action) else
                'down' if re.search(r'\b(?:sink\w*|fall\w*|sett\w*|descend\w*|downwards?)\b',action) else None)
    if vertical and spec['direction'] != vertical:
        return None
    # A static subject mentioned in a scene is not sufficient evidence of motion.
    families = (r'\b(?:ris\w*|ascend\w*|upwards?|lift\w*)\b',
                r'\b(?:sink\w*|fall\w*|sett\w*|descend\w*|downwards?)\b',
                r'\b(?:flow\w*|mov\w*|drift\w*|travel\w*|reced\w*|stream\w*|blow\w*|spread\w*|rush\w*|pour\w*|circulat\w*|sweep\w*|float\w*)\b')
    if not any(re.search(f, action, re.I) and re.search(f, line + ' ' + image, re.I) for f in families):
        return None
    setting, color = MATERIALS[subject]
    process = {'setting':setting, 'streams':[{
        'path': deepcopy(PATHS[spec['direction']]), 'count': 28, 'spread':[.05,.045],
        'radii':[2.5,3.5], 'timing':[.08,.94], 'repeat':False, 'color':color,
    }], 'labels':[{'position':[.5,.28], 'text':subject.capitalize()+' (schematic)'}]}
    # No fabricated cue: fixed normalized timing is already supported by streams.
    validate_process(process)
    return {'background':'procedural','process':process}


def coverage(plan, settings, deps):
    from editorial import direct_sequence, inspect_scenes
    directions=direct_sequence(plan['scenes'],settings['topic'],inspect_scenes(plan['scenes']))
    return deps.motion_coverage({f'scene-{i:02d}':row for i,row in enumerate(directions,1)})


def repair(plan, settings, job, deps):
    """One local, constrained visual-planning call only if needed; keep its result on disk."""
    result=deepcopy(plan)
    initial=coverage(result,settings,deps)
    if len(initial['animated'])>=initial['minimum']:
        return result
    import os
    if os.getenv('FACTORY_LOCAL_MOTION_REPAIR','1')!='1' or not deps.STRONG_MODEL.is_file():
        return result
    indices=[int(s.split('-')[-1]) for s in initial['stills']]
    data={'title':settings['topic'],'scenes':[{'index':i,**{k:result['scenes'][i-1][k] for k in ('narration','image','label')}} for i in indices]}
    stage='motion-adapter-'+hashlib.sha256(json.dumps([GUIDE,data],sort_keys=True).encode()).hexdigest()[:14]
    saved=job/(stage+'.json')
    response_schema=deps.object_schema({'scenes':{'type':'array','minItems':len(indices),'maxItems':len(indices),
        'items':deps.object_schema({'index':{'type':'integer','enum':indices},'animation':spec_schema(deps)})}})
    if saved.is_file():
        answer=json.loads(saved.read_text())
    else:
        print('Repairing visual actions with the installed local model; no cloud requests.',flush=True)
        answer=deps.qwen_json(job,stage,GUIDE+' Keep existing narration and topic unchanged. Return one animation decision for each supplied scene index.',data,response_schema,1400)
        deps.write(saved,answer)
    rows=answer.get('scenes') if isinstance(answer,dict) else None
    if not isinstance(rows,list) or len(rows)!=len(indices) or any(not isinstance(r,dict) or type(r.get('index')) is not int for r in rows) or sorted(r['index'] for r in rows)!=indices:
        raise ValueError('Local motion director did not return each requested scene exactly once')
    for row in rows:
        i=row['index']
        try:
            spec=normalize_spec(row.get('animation'))
        except ValueError:
            continue
        candidate={**result['scenes'][i-1],'animation':spec}
        if compile_spec(candidate):
            result['scenes'][i-1]=candidate
    return result
