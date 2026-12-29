#!/usr/bin/env python3
"""OB37.13: keep the original arrow Quad facing the top-down minimap camera."""
from pathlib import Path
import argparse, shutil, time
from update_map import MINIMAP, BOSS_ARROW
from update_enemy_sync import ROOT, patch

HELPER = ROOT/'ObNativeArrowPlane.cs'
SOURCE = '''using UnityEngine;

// Exported PortalArrow: a native XY Quad with local X rotation of 90 degrees.
// A yaw-only assignment turns a same-object Quad edge-on to the minimap.
// Keep the native texture, material, scale, heading and visibility thresholds.
internal static class ObNativeArrowPlane
{
    private static int reports;

    internal static Quaternion Rotation(Transform root, MeshRenderer renderer, float angle, bool firstVisible)
    {
        if (renderer == null) return Quaternion.Euler(0f, angle, 0f);
        Transform visual = renderer.transform;
        bool sameRoot = visual == root;
        Quaternion pose = Quaternion.Euler(sameRoot ? 90f : 0f, angle, 0f);
        if (firstVisible)
        {
            // A correctly oriented child already provides the pitch; never
            // rotate it again. Repair only a child left edge-on by the export.
            Vector3 localNormal = root.InverseTransformDirection(visual.forward);
            if (!sameRoot && Mathf.Abs(localNormal.y) < .01f)
            {
                visual.rotation = Quaternion.FromToRotation(visual.forward, -root.up) * visual.rotation;
                localNormal = root.InverseTransformDirection(visual.forward);
            }
            Vector3 normal = pose * (sameRoot ? Vector3.forward : localNormal);
            if (reports++ < 12) Debug.Log("[OB37.13 map] sameRoot=" + sameRoot + " nativeNormal=" + localNormal +
                " facing=" + Mathf.Abs(Vector3.Dot(normal, Vector3.up)));
        }
        return pose;
    }
}
'''


def changes(root):
    if (root/'Temp/UnityLockfile').exists(): raise ValueError('Close Unity first')
    edits={}
    for rel,old,new in (
        (MINIMAP, 'arrow.transform.rotation = Quaternion.Euler(0f, angle, 0f);',
            'arrow.transform.rotation = ObNativeArrowPlane.Rotation(arrow.transform, arrow.arrowRenderer, angle, !arrow.obReported);'),
        (BOSS_ARROW, 'transform.rotation = Quaternion.Euler(0f, angle, 0f);',
            'transform.rotation = ObNativeArrowPlane.Rotation(transform, meshRenderer, angle, !obReported);')):
        p=root/rel
        if p.is_symlink() or not p.is_file() or root not in p.resolve().parents: raise ValueError(str(rel))
        src=p.read_text(encoding='utf-8-sig')
        if 'obReported' not in src: raise ValueError(f'Prior map setup missing: {rel}')
        updated=patch(src,old,new,str(rel)+' native Quad pitch')
        if src!=updated: edits[p]=updated
    p=root/HELPER
    if p.is_symlink() or root not in p.resolve().parents: raise ValueError(str(HELPER))
    if p.exists():
        if p.read_text(encoding='utf-8-sig')!=SOURCE: raise ValueError(f'Unexpected file: {HELPER}')
    else: edits[p]=SOURCE
    return edits


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace',type=Path);parser.add_argument('--check',action='store_true')
    a=parser.parse_args();root=a.workspace.expanduser().resolve();edits=changes(root)
    if a.check: print(f'OB37.13 arrow plane preflight: {len(edits)} edits, no writes.');return
    if not edits: print('OB37.13 arrow plane already installed.');return
    backup=root.parent/f'omni-arrow-plane-backup-{time.time_ns()}'
    created=[]
    for p in edits:
        if p.exists():
            saved=backup/p.relative_to(root);saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,saved)
        else:created.append(p)
    try:
        for p,s in edits.items():p.write_text(s,encoding='utf-8')
    except Exception:
        for p in edits:
            if p in created:p.unlink(missing_ok=True)
            else:shutil.copy2(backup/p.relative_to(root),p)
        raise
    print(f'OB37.13 native Quad pitch installed ({len(edits)} files); backup {backup}')

if __name__=='__main__':main()
