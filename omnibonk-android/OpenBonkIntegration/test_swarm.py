"""dotnet 8. Pass core plugin or OmniBonkAndroid folder, then pinned OpenBonk Assembly-CSharp source root."""
from pathlib import Path
import tempfile,sys,subprocess
p,n=map(Path,sys.argv[1:3])
def extract(f,key):
 s=f.read_text()
 i=s.index(key);depth=0
 for j in range(s.index('{',i),len(s)):
  depth+=(s[j]=='{')-(s[j]=='}')
  if not depth:return s[i:j+1]
 raise ValueError(key)
def native(f,key):return extract(next(n.rglob(f+'.cs')),key)
def source(f,key):return extract(p/(f+'.cs'),key)
e='Patches/Enemies/Enemy';m=e+'MovementRb'
sync=(p/'Services/SynchronizationService.cs').read_text()
assert 'IsServerMode() == true && ModConfig.NativeFleeing.Value' in sync
assert 'RewardProtection.Cancel(true);' in sync and 'RewardProtection.Cancel(false);' in sync
assert 'RewardProtection.Cancel(false);' in (p/'Scripts/NetworkHandler.cs').read_text()
for f in ['LevelUpScreen','ChestWindowUI']:
 t=(p/'Patches'/(f+'.cs')).read_text()
 assert t.count('RewardProtection.End(ticket);')==2 and t.count('RewardProtection.Begin()')==2
 assert 'float timer = 5f;' in t and 'IsSharedExperienceEnabled()' in t
cs="""
using Assets.Scripts.Actors.Player;
namespace Assets.Scripts.Actors.Player {class MyPlayer{
 public bool isTeleporting,isInvincible,dead;
 public bool IsDead()=>dead;
 public Transform transform=new();
 public Inventory inventory=new();
 public Action A_Collided,A_CollidedEnemy;
 public int enemyLayer=8;public float enemyAttackCooldown=.3f;
 Dictionary<GameObject,float> enemyCooldowns=new();
"""+native('MyPlayer','public bool CanTakeDamage()')+native('MyPlayer','private void OnCollisionStay').replace('private','public',1)+"""
}}
class Inventory{public Health playerHealth=new();}
class Health{
 public int hits,hp=5;public bool cooldown;
 public bool DamageCooldown()=>cooldown;
 public void DamagePlayer(Enemy enemy,Vector3 direction){if(CanTakeDamage())hits++;}
"""+native('PlayerHealth','public bool CanTakeDamage()').replace('MyPlayer.Instance','GameManager.Instance.player')+native('PlayerHealth','public bool IsDead()')+"""
}
class GameObject{public int layer=8;}
class Collision{public GameObject gameObject=new();public Enemy collider=new();public Vector3 point;public Collision GetContact(int i)=>this;}
class EnemyManager{public static EnemyManager Instance=new();public bool GetEnemy(Enemy c,out Enemy e){e=c;return e!=null;}}
class MyTime{public static float time;public static bool paused;}
class GameManager{public static GameManager Instance=new();public MyPlayer player=new();}
class Plugin{public static Plugin Instance=new();public bool IS_MANUAL_INVINCIBLE;}
class LevelUpScreenPatches{public static int stops;public static void StopCountdown()=>stops++;}
class ChestWindowUiPatches:LevelUpScreenPatches{}
"""+source('Patches/LevelUpScreen','internal static class RewardProtection')+"""
record struct Vector3(float x){public static Vector3 operator*(Vector3 a,float b)=>new(a.x*b);public static Vector3 operator-(Vector3 a,Vector3 b)=>new(a.x-b.x);}
class Transform{public Vector3 position;}
class Data{public bool isRunningFromPlayer;public float minStayAtDistance;}
class Enemy{public Data enemyData=new();public float maxHp=10,hp=10,minStayAtDistance,maxStayAtDistance;public EnemyMovementRb enemyMovement;
"""+native('Enemy','public bool IsRunningFromPlayer()')+native('Enemy','private bool IsStationary()').replace('private','public',1)+"""
}
class EnemyMovementRb{public enum State{Normal,Sucked}public State state;public float distanceToTarget;public Enemy enemy=new();public Transform transform=new();}
class DynamicData{public static uint? id;public static DynamicData For(Enemy e)=>new();public T Get<T>(string key)=>(T)(object)id;}
class Sync{public bool online=true;public bool HasNetplaySessionStarted()=>online;}
class Players{public uint ConnectionId=1;public MyPlayer Model=new();public Players GetLocalPlayer()=>this;public Players GetNetPlayerByNetplayId(uint id)=>this;}
class EnemyMovementRbPatch{
 public static bool NativeFleeing;
 static Sync synchronizationService=new();static Players playerManagerService=new();
"""+source(e,'public static bool IsRunningFromPlayer_Prefix')+source(e,'public static bool IsStationary_Prefix')+source(m,'internal static Vector3 RetreatTarget')+source(m,'public static bool GetTargetPosition_PostFix')+"""
 static int count;static void Check(bool b){if(!b)throw new Exception("Case "+(count+1));count++;}
 static void Main(){
 var p=GameManager.Instance.player;var c=new Collision();var h=p.inventory.playerHealth;
 p.OnCollisionStay(c);Check(h.hits==1);p.OnCollisionStay(c);Check(h.hits==1);
 MyTime.time=1;MyTime.paused=true;p.OnCollisionStay(c);Check(h.hits==1);MyTime.paused=false;
 p.isInvincible=true;p.OnCollisionStay(c);Check(h.hits==1);p.isInvincible=false;
 h.cooldown=true;p.OnCollisionStay(c);Check(h.hits==1);h.cooldown=false;
 MyTime.time=2;p.isTeleporting=true;p.OnCollisionStay(c);Check(h.hits==2);
 h.hp=0;Check(h.IsDead()&&!h.CanTakeDamage());h.hp=1;Check(!h.IsDead()&&h.CanTakeDamage());
 Check(RewardProtection.Begin()==0);p.isTeleporting=false;
 uint a=RewardProtection.Begin(),b=RewardProtection.Begin();RewardProtection.End(a);Check(RewardProtection.Active(b)&&p.isTeleporting);
 RewardProtection.End(b);Check(!p.isTeleporting&&!Plugin.Instance.IS_MANUAL_INVINCIBLE);
 a=RewardProtection.Begin();RewardProtection.Cancel(true);Check(!Plugin.Instance.IS_MANUAL_INVINCIBLE&&p.isTeleporting);
 RewardProtection.End(a);Check(p.isTeleporting);p.isTeleporting=false;
 a=RewardProtection.Begin();RewardProtection.Cancel(false);Check(!p.isTeleporting&&LevelUpScreenPatches.stops==4);
 a=RewardProtection.Begin();GameManager.Instance.player=new(){isTeleporting=true};RewardProtection.End(a);Check(GameManager.Instance.player.isTeleporting);
 GameManager.Instance.player=p;p.isTeleporting=false;p.dead=true;Check(RewardProtection.Begin()==0);p.dead=false;
 var move=new EnemyMovementRb();var enemy=move.enemy;enemy.enemyMovement=move;
 move.transform.position=new(10);p.transform.position=new(1);playerManagerService.Model.transform.position=new(15);
 Vector3 pos=new();bool value=true;DynamicData.id=1;
 Check(!IsRunningFromPlayer_Prefix(ref value)&&!value);Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==1);
 NativeFleeing=true;Check(IsRunningFromPlayer_Prefix(ref value)&&IsStationary_Prefix(ref value));
 Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==1);
 enemy.enemyData.isRunningFromPlayer=true;Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==1);
 enemy.hp=9;Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==19);
 DynamicData.id=2;Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==5);
 enemy.enemyData.isRunningFromPlayer=false;Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==15);
 enemy.enemyData.minStayAtDistance=6;enemy.minStayAtDistance=5;enemy.maxStayAtDistance=12;
 move.distanceToTarget=4;Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==5);
 move.distanceToTarget=5;Check(!enemy.IsStationary()&&!enemy.IsRunningFromPlayer());
 move.distanceToTarget=7;Check(enemy.IsStationary()&&!enemy.IsRunningFromPlayer());
 move.distanceToTarget=12;Check(!enemy.IsStationary()&&!enemy.IsRunningFromPlayer());
 move.distanceToTarget=14;Check(!GetTargetPosition_PostFix(ref pos,move)&&pos.x==15);
 move.state=EnemyMovementRb.State.Sucked;Check(GetTargetPosition_PostFix(ref pos,move));
 synchronizationService.online=false;NativeFleeing=false;Check(IsRunningFromPlayer_Prefix(ref value)&&GetTargetPosition_PostFix(ref pos,move));
 Console.WriteLine(count+" collision, timer and movement checks passed");
 }}
"""
with tempfile.TemporaryDirectory() as d:
 d=Path(d);(d/'Program.cs').write_text(cs)
 (d/'T.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings><OutputType>Exe</OutputType></PropertyGroup></Project>')
 subprocess.run(['dotnet','run','-c','Release','-p:NuGetAudit=false'],cwd=d,check=True)
