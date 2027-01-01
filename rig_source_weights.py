"""Validate named source weights against the actual target skeleton."""
import math


def rebind_source_weights(data, count, target_names):
    if not isinstance(data, dict):
        return None
    names, joints, weights = (data.get(key) for key in ('names','joints','weights'))
    if (not all(isinstance(values,list) for values in (names,joints,weights))
            or not 4 <= len(names) <= 1024 or len(joints) != count*4 or len(weights) != count*4):
        return None
    if not all(isinstance(name,str) and len(name) <= 144 for name in names):
        return None
    lookup={name.casefold():index for index,name in enumerate(target_names) if name}
    mapped=[lookup.get(name.casefold()) if name else None for name in names]
    if len({index for index in mapped if index is not None and target_names[index].startswith('SKEL_')}) < 4:
        return None
    rows=[]
    for start in range(0,len(weights),4):
        fused={}
        for joint,weight in zip(joints[start:start+4],weights[start:start+4]):
            if (type(joint) is not int or not 0 <= joint < len(names) or type(weight) not in (int,float)
                    or not math.isfinite(weight) or not 0 <= weight <= 1):
                return None
            if not weight:
                continue
            target=mapped[joint]
            if target is None:
                return None
            fused[target]=fused.get(target,0)+weight
        if abs(sum(fused.values())-1)>.035:
            return None
        rows.append(sorted(fused.items(),key=lambda entry:-entry[1]))
    return rows
