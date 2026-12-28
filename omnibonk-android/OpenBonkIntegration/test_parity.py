"""Run against a generated, already OB37-patched source workspace. No game assets."""
from pathlib import Path
import subprocess, sys, tempfile
from update_parity import changes, ROOT, OMNI, SYNC, MINIMAP
w=Path(sys.argv[1]).resolve()
assert not changes(w), 'apply OB37 first'
def code(path, start, end):
    source=(w/path).read_text()
    i=source.rindex(start)
    return source[i:source.index(end,i)]
def method(path,start):
    source=(w/path).read_text()
    i=source.rindex(start)
    depth=0
    for n in range(source.index('{',i),len(source)):
        depth+=(source[n]=='{')-(source[n]=='}')
        if not depth:return source[i:n+1]
    raise ValueError(start)
svc=OMNI/'Services/PickupManagerService.cs'
cam=OMNI/'Scripts/CameraSwitcher.cs'
program='''
using System.Collections.Concurrent;
using MonoMod.Utils;
class Pickup {
 public int value; public EPickup ePickup; public float readyForPickupTime;
 public void AddValue(int n)=>value+=n;
}
enum EPickup{Xp,Gold}
class PickupManager {
 public static PickupManager Instance=new();
 public int spawns, despawns;
 public void DespawnPickup(Pickup p)=>despawns++;
 public Pickup SpawnPickup(EPickup type,Vector3 pos,int value,bool random){
   spawns++;return new Pickup{ePickup=type,value=value};
 }
}
interface IGameNetworkMessage{}
class PickupApplied:IGameNetworkMessage{public uint PickupId,OwnerId;}
class SpawnedPickup:IGameNetworkMessage{public uint Id;public Vector3 Position;public int Value,Pickup;}
enum NetDelivery{ReliableOrdered}
class Plugin{public static bool CAN_SPAWN_PICKUPS; public static Plugin Log=new(); public void LogWarning(string s)=>throw new Exception(s);}
class PickupLifetimeDiagnostics{public static void RecordRegistered(uint id){}public static int Misses;public static void RecordMiss(string s,uint id){if(s!="OnPickupApplied")throw new Exception(s);Misses++;}}
class Vector3{
 public Vector3 ToNumericsVector3()=>this;
 public Vector3 ToUnityVector3()=>this;
 public static Vector3 zero=>new();
 public double x,sqrMagnitude;
 public Vector3 normalized=>new(){x=Math.Sign(x),sqrMagnitude=x==0?0:1};
 public static Vector3 operator -(Vector3 a,Vector3 b)=>new(){x=a.x-b.x};
 public Vector3 GetFeetPosition()=>this;
}
class EnemyTargeting{public static Vector3 target;public static Vector3 GetEnemy(Vector3 pos,float r,int k,bool b,object o)=>target;}
namespace OmniBonk.Android {class AndroidHookGate {public static bool Enabled=true;}}
class Attack{public Vector3 obVolleyDirection;}
class MyPlayer{public static Vector3 Instance;}
struct Vector2{public float x,y;public Vector2(float x,float y){this.x=x;this.y=y;}}
class Controls{public float sensitivity=2,controller_sensitivity=3;public int inverted_horizontal_axis,inverted_vertical_axis;public Controls config=>this; public Controls cfControlSettings=>this;}
class SaveManager{public static Controls Instance=new();}
class ChallengesTracker{public static bool inverted;public static bool HasChallengeModifier(string s)=>inverted;}
class Test{
 static int count;
 static void Check(bool b){count++;if(!b)throw new Exception("check "+count);}
 ConcurrentDictionary<uint,Pickup> spawnedPickups=new();
 int currentPickupId;
 Test pickupManagerService=>this;
 Test udpClientService=>this;
 Test gameBalanceService=>this;
 int GetPickupXpValue()=>2;
 bool IsSharedExperienceEnabled()=>true;
 bool? IsServerMode()=>true;
 SpawnedPickup packet;
 PickupApplied applied;
 Test playerManagerService=>this;
 public uint ConnectionId=>1;
 Test GetLocalPlayer()=>this;
 void SendToAllClients(IGameNetworkMessage m,NetDelivery d){if(m is SpawnedPickup sp)packet=sp;else applied=(PickupApplied)m;}
 void SendToHost(IGameNetworkMessage m,NetDelivery d)=>applied=(PickupApplied)m;
''' + ''.join(method(svc,m) for m in ['public Pickup GetPickupById','public uint AddSpawnedPickup','public void SetSpawnedPickup','public KeyValuePair<uint, Pickup> GetPickupByReference','public void RemoveSpawnedPickupById'])+method(SYNC,'public void OnPickupSpawned')+method(SYNC,'private void OnReceivedSpawnedPickup')+method(SYNC,'public void OnPickupApplied')+method(ROOT/'PlayerInput.cs','internal static Vector2 ObRotationAxes')+'''
 static Vector3 baseDir;
 static bool Shoot(Attack weaponAttack,int projectileIndex){
 float projectileSpeed=1,speedReduction=1;var transform=new {position=MyPlayer.Instance};
 '''+code(ROOT/'ProjectileArrow.cs','bool online =','Vector3 normal =')+'''
 return true;
 }
 static int Visible(params (float distance,bool visible)[] peers){
 int drawn=0;
 foreach(var peer in peers){
 float threshold=95f,distance=peer.distance;
 var arrow=new Arrow(peer.visible);
 '''+code(MINIMAP,'if (!arrow.gameObject.activeInHierarchy)','Vector3 direction = arrow.target')+'''
 if(arrow.activeInHierarchy)drawn++;
 }
 return drawn;
 }
 class Arrow{public Arrow gameObject=>this; public bool activeInHierarchy;public Arrow(bool on)=>activeInHierarchy=on;public void SetActive(bool b)=>activeInHierarchy=b;}
 class Camera {
 public struct Vector3 { public float x,y; public static Vector3 zero=>default; }
 static class Mathf {public static float Clamp(float x,float min,float max)=>Math.Clamp(x,min,max);}
 public float yaw,pitch;
 Vector3 lastPlayerRotation;
 class GameManager {
  public static GameManager Instance=new();
  public GameManager player=>this;
  public GameManager playerInput=>this;
  public Vector3 cameraRotation;
 }
 public void Switch(float y,float x) {
  GameManager.Instance.cameraRotation=new Vector3{x=x,y=y};
  '''+code(cam,'var localInput =','isFollowingTarget = true;')+'''
  yaw=y;pitch=x;
 }
 '''+method(cam,'private void AddRotation')+method(cam,'public void UpdateFromPlayerRotation')+'''
 }
 static void Main(){
 var view=new Camera();view.Switch(359,17);
 view.UpdateFromPlayerRotation(new(){y=359,x=17});Check(view.yaw==359&&view.pitch==17);
 view.UpdateFromPlayerRotation(new(){y=1,x=19});Check(view.yaw==361&&view.pitch==19);
 view.Switch(142,-21);view.UpdateFromPlayerRotation(new(){y=142,x=-21});Check(view.yaw==142&&view.pitch==-21);
 var stick=ObRotationAxes(0,0,1,-1,0,0,.02f);Check(stick.x==3&&stick.y==-3);
 var h=new Test();var c=new Test();var p=new Pickup{value=1,readyForPickupTime=3};
 h.OnPickupSpawned(p,EPickup.Xp,new(),1);
 var id=h.packet.Id;Check(id!=0 && p.readyForPickupTime==5);c.OnReceivedSpawnedPickup(h.packet);
 p.AddValue(5);h.OnPickupSpawned(p,EPickup.Xp,new(),5);
 Check(h.packet.Id==id && p.readyForPickupTime==5 && h.spawnedPickups.Count==1);
 c.OnReceivedSpawnedPickup(h.packet);c.OnReceivedSpawnedPickup(h.packet);
 Check(c.GetPickupById(id).value==6 && PickupManager.Instance.spawns==1 && c.GetPickupById(id).readyForPickupTime==0);
 Check(c.GetPickupByReference(c.GetPickupById(id)).Key==id);
 h.RemoveSpawnedPickupById(id);Check(h.GetPickupByReference(p).Key==0);
 p.readyForPickupTime=10; // native reuse resets the timer
 h.OnPickupSpawned(p,EPickup.Xp,new(),1);Check(h.packet.Id!=id && p.readyForPickupTime==12);
 h.RemoveSpawnedPickupById(id);Check(h.GetPickupByReference(p).Key==h.packet.Id);
 // Native ApplyPickup calls PickupTriggered before the postfix.
 var untracked=new Pickup{value=1};
 PickupManager.Instance.DespawnPickup(untracked);
 int released=PickupManager.Instance.despawns;
 h.OnPickupApplied(untracked);
 Check(PickupManager.Instance.despawns==released && PickupLifetimeDiagnostics.Misses==1);
 uint tracked=h.packet.Id;
 PickupManager.Instance.DespawnPickup(p);released=PickupManager.Instance.despawns;
 h.OnPickupApplied(p);
 Check(PickupManager.Instance.despawns==released && h.applied.PickupId==tracked && h.GetPickupByReference(p).Key==0);
 var a=new Attack();var b=new Attack();
 MyPlayer.Instance=new(){x=1};EnemyTargeting.target=new(){x=5};
 Check(Shoot(a,0)&&a.obVolleyDirection.x==1);
 MyPlayer.Instance=new(){x=9};Check(Shoot(b,0)&&b.obVolleyDirection.x==-1);
 Check(Shoot(a,1)&&a.obVolleyDirection.x==1);
 EnemyTargeting.target=null;Check(!Shoot(a,0)&&!Shoot(a,1)&&Shoot(b,1));
 Check(Visible((1,true),(110,false),(113,true),(12,false),(200,true))==3);
 Check(Visible((95,false),(95,true))==1);
 var v=ObRotationAxes(2,3,0,0,0,0,1);Check(v.x==4&&v.y==-6);
 SaveManager.Instance.inverted_horizontal_axis=1;SaveManager.Instance.inverted_vertical_axis=1;
 v=ObRotationAxes(2,3,0,0,0,0,1);Check(v.x==-4&&v.y==6);
 ChallengesTracker.inverted=true;
 v=ObRotationAxes(2,3,0,0,0,0,1);Check(v.x==4&&v.y==-6);
 Console.WriteLine(count+" OB37 method checks passed");
 }
}
'''
assert 'AddRotation(axes.x,axes.y)' in method(cam,'public void Update()')
assert 'swordProjectileInstance.transform.position = Quantizer.Dequantize(projectile.Position)' in (w/SYNC).read_text()
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    (d/'Program.cs').write_text(program)
    (d/'ManagedDynamicData.cs').write_bytes((w/OMNI/'ManagedDynamicData.cs').read_bytes())
    (d/'Test.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>')
    subprocess.run(['dotnet','run','-c','Release','-p:NuGetAudit=false'],cwd=d,check=True)

