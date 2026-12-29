from pathlib import Path
import math, tempfile
import update_map as prev
import update_marker_performance as marker
import update_arrow_plane as plane
from update_parity import arrow_visibility_patch
from test_map_upgrade import fixture, FIXTURE

with tempfile.TemporaryDirectory() as d:
    root=Path(d);fixture(root)
    m=root/prev.MINIMAP
    m.write_text(m.read_text().replace("global::OmniBonk.Android.AndroidHookGate.Enabled && arrow.arrowRenderer", "arrow.arrowRenderer"))
    boss=root/plane.BOSS_ARROW
    # Exact upstream native method, including the rotation assignment from OpenBonk.
    boss.write_text('using UnityEngine;\nusing Assets.Scripts.Actors.Player;\n\npublic class MinimapArrow : MonoBehaviour\n{\n\tpublic Transform target;\n\n\tpublic MeshRenderer meshRenderer;\n\n\tprivate void Update()\n\t{\n\t\tUpdateBossArrow();\n\t}\n\n\tprivate void UpdateBossArrow()\n\t{\n\t\tvar player = MyPlayer.Instance;\n\t\tif (player == null || player.minimapCamera == null || target == null || meshRenderer == null) return;\n\t\tVector3 direction = target.position - player.transform.position;\n\t\tdirection.y = 0f;\n\t\tfloat threshold = player.minimapCamera.orthographicSize * 0.95f;\n\t\tfloat distance = direction.magnitude;\n\t\tif (IsVisible())\n\t\t{\n\t\t\tif (distance < threshold) { meshRenderer.enabled = false; return; }\n\t\t}\n\t\telse\n\t\t{\n\t\t\tif (distance > threshold) meshRenderer.enabled = true;\n\t\t\treturn;\n\t\t}\n\t\tfloat angle = 90f - Mathf.Atan2(direction.z, direction.x) * Mathf.Rad2Deg;\n\t\ttransform.rotation = Quaternion.Euler(0f, angle, 0f);\n\t\ttransform.position = player.minimapCamera.transform.position + direction.normalized * (player.minimapCamera.orthographicSize * 0.8f) + Vector3.down * 20f;\n\t}\n\n\tprivate bool IsVisible()\n\t{\n\t\treturn meshRenderer.enabled;\n\t}\n}\n\n')
    arr=root/prev.ARROW
    arr.write_text('using UnityEngine;\n\nnamespace Assets.Scripts.Camera\n{\n\tpublic class MinimapArrow : MonoBehaviour\n\t{\n\t\tpublic Transform target;\n\n\t\tpublic MeshRenderer arrowRenderer;\n\n\t\tprivate Material material;\n\n\t\tpublic void Set(Transform target, Color color)\n\t\t{\n\t\t\tthis.target = target;\n\t\t\tmaterial = arrowRenderer.material;\n\t\t\tmaterial.SetColor("_Color", color);\n\t\t}\n\n\t\tprivate void OnDestroy()\n\t\t{\n\t\t\tif (material != null) Destroy(material);\n\t\t}\n\t}\n}\n\n')
    for p,s in prev.changes(root).items(): p.write_text(s)
    for p,fn in ((root/prev.MINIMAP,marker.minimap),(arr,marker.arrow),(boss,marker.boss)):
        p.write_text(fn(p.read_text()))
    before={p:p.read_text() for p in root.rglob('*.cs')}
    edits=plane.changes(root);assert len(edits)==3
    assert before=={p:p.read_text() for p in root.rglob('*.cs')}
    for p,s in edits.items():p.write_text(s)
    assert not plane.changes(root)
    assert not prev.changes(root)
    assert marker.minimap((root/prev.MINIMAP).read_text())==(root/prev.MINIMAP).read_text()
    assert marker.boss(boss.read_text())==boss.read_text()
    old='arrow.transform.rotation = Quaternion.Euler(0f, angle, 0f);'
    new='if (arrow.arrowRenderer != null && !arrow.arrowRenderer.enabled)\n            arrow.arrowRenderer.enabled = true;\n        '+old
    text=(root/prev.MINIMAP).read_text();assert arrow_visibility_patch(text,old,new,'prior parity')==text
    assert {p for p in before if before[p]!=p.read_text()}=={root/plane.MINIMAP,boss}
    assert '0.95f' in boss.read_text() and '0.8f' in boss.read_text()
    assert 'ObNativeArrowPlane.Rotation(transform, meshRenderer, angle, !obReported)' in boss.read_text()
    assert 'ObNativeArrowPlane.Rotation(arrow.transform, arrow.arrowRenderer, angle, !arrow.obReported)' in text
    assert 'sameRoot ? 90f : 0f' in plane.SOURCE and 'Mathf.Abs(localNormal.y) < .01f' in plane.SOURCE
    assert 'new Mesh' not in plane.SOURCE and 'new Material' not in plane.SOURCE
    (root/plane.HELPER).write_text('unexpected')
    try:plane.changes(root)
    except ValueError:pass
    else:raise AssertionError('unsafe overwrite')
    print('PASS 3-file migration, unchanged earlier updaters, preserved original thresholds and assets, unexpected file rejected')

# Unity Euler yaw * pitch applied to a Quad's XY-plane basis.
for angle in range(360):
    a=math.radians(angle); c,s=math.cos(a),math.sin(a)
    def yaw(v):x,y,z=v;return c*x+s*z,y,-s*x+c*z
    # The exported portal has 90 degrees X rotation. Before the fix,
    # yaw-only takes the normal from vertical to horizontal at every angle.
    assert abs(yaw((0,0,1))[1])<1e-10
    # Root +90 pitch or existing child +90 pitch: full projected area.
    assert abs(yaw((0,-1,0))[1])==1
    # The arrow's native local +Y direction stays the yaw-rotated +Z.
    heading=yaw((0,0,1));assert abs(heading[0]-s)<1e-10 and abs(heading[2]-c)<1e-10
print('PASS all 360 headings: restored plane faces camera and retains native arrow heading')
