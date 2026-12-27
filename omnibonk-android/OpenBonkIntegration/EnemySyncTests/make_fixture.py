import sys,re,shutil
from pathlib import Path
root=Path(sys.argv[1])/'Assets/Scripts/Assembly-CSharp'
out=Path(__file__).parent
for file in ['EnemyInterpolator.cs','EnemyInterpolatorManager.cs']:
    source=root/'OmniBonkAndroid/Scripts/Snapshot'/file
    if source.is_file():shutil.copyfile(source,out/file)

def method(source,signature):
    start=source.index(signature); brace=source.index('{',start);depth=1;end=brace+1
    while depth:
        c=source[end];depth+=int(c=='{')-int(c=='}');end+=1
    return source[start:end]
enemy=(root/'Assets/Scripts/Actors/Enemies/Enemy.cs').read_text()
teleport=method(enemy,'private IEnumerator StartTeleporting(')
name=re.search(r'__ob_native_StartTeleporting_\d+',teleport).group()
(out/'Teleport.cs').write_text('''using System.Collections; using UnityEngine;
namespace Assets.Scripts.Actors.Enemies {
public partial class Enemy {
public Collider collider = new Collider(); public int nativeCalls; public int registeredSpawns;
public bool SimulateSpawn(bool skipStart=true){var routine = StartTeleporting(new Vector3(1,2,3), skipStart); if(routine==null) throw new NullReferenceException("routine is null"); bool first=routine.MoveNext(); registeredSpawns++; return first;}
'''+teleport+'\nprivate IEnumerator '+name+'''(Vector3 toPosition,bool skipStart){nativeCalls++;yield return null;}
}}
''')
mini=(root/'Assets/Scripts/Camera/MinimapCamera.cs').read_text(); wrapper=method(mini,'private void UpdateArrows()');mname=re.search(r'__ob_native_UpdateArrows_\d+',wrapper).group();native=method(mini,'private void '+mname+'()')
(out/'Minimap.cs').write_text('''using UnityEngine;using System.Collections.Generic;
namespace Assets.Scripts.Camera {
public class MinimapCamera {
public CameraStub minimapCamera = new CameraStub(); public Transform transform=new Transform(); public Dictionary<Transform,MinimapArrow> arrowDict=new Dictionary<Transform,MinimapArrow>(); public void Tick()=>UpdateArrows();
'''+wrapper+'\n'+native+'\n}}\n')
