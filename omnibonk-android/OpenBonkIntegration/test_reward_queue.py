"""Compile the installed encounter and dropped chest methods with small game doubles."""
import sys, tempfile, subprocess
from pathlib import Path
src=Path(sys.argv[1])
if (src/'Assets').exists(): src=src/'Assets/Scripts/Assembly-CSharp/OmniBonkAndroid'
def method(file, name):
    s=(src/'Patches'/file).read_text(encoding='utf-8-sig')
    a=s.index(name)
    level=0
    for i in range(s.index('{',a),len(s)):
        level+=(s[i]=='{')-(s[i]=='}')
        if not level:return s[a:i+1]
    raise ValueError(name)
cs="""
enum EEncounter{Chest,Shrine}
class Player{
 public bool dead,isTeleporting,input=true;public Player playerInput=>this;
 public bool CanInput()=>input;public bool IsDead()=>dead;
 public Collider transform=new();public Collider GetComponent<T>()=>transform;
}
class GameManager{public static GameManager Instance=new();public Player player=new();}
class Plugin{public static Plugin Instance=new(),Log=new();public bool IS_MANUAL_INVINCIBLE;public void LogInfo(string s){}}
class Collider{public Collider transform=>this;public bool IsChildOf(Collider p)=>false;}
class OpenChest{public bool pickedup,activeInHierarchy=true;public float readyForPickupTime=1;public OpenChest gameObject=>this;}
class UiManager{public static UiManager Instance=new();public EncounterWindows encounterWindows=new();}
class Sync{
 public bool online=true,shared,loading;public int reports,finished;
 public void OnChestOpened(OpenChest c)=>reports++;public bool IsLoadingNextLevel()=>loading;
 public bool HasNetplaySessionStarted()=>online; public bool IsSharedExperienceEnabled()=>shared;
 public void RewardFinished()=>finished++; public bool HasWaitedTooLong()=>false;
 public float WaitFailsafeSeconds=>1;public void ForceCloseEncounter(string s)=>throw new Exception();
}
class MyTime{public static float time=1;public static void Pause(){}}
record Vector2(int x,int y);
class ScreenTextHelper{public static void Show(string s,Vector2 v){}}
class EncounterWindows{
 public OpenChest activeEncounterWindow;public bool encounterInProgress;
 public Queue<EEncounter> rewardQueue=new();public List<EEncounter> shown=new(),next=new();
 public void PopReward(){if(Test.PopReward_Prefix()){shown.Add(rewardQueue.Dequeue());encounterInProgress=true;}}
 public void Add(EEncounter e){
  if(!Test.AddEncounter_Prefix(this,e))return;
  if(GameManager.Instance.player.isTeleporting){next.Add(e);return;}
  rewardQueue.Enqueue(e);if(!encounterInProgress)PopReward();
 }
}
class Test{
 static Sync synchronizationService=new(),encounterService=new();
 static void ClosePauseMenu(){}
"""+''.join(method('EncounterWindow.cs',sig) for sig in ['public static bool AddEncounter_Prefix','public static void LateUpdate_Prefix','public static bool PopReward_Prefix'])+''.join(method('OpenChest.cs',sig) for sig in ['internal static bool IsLocalCollider','public static bool OnTriggerStay_Prefix','public static void OnTriggerStay_Postfix'])+"""
 static int count;static void Check(bool v){if(!v)throw new Exception("check "+(count+1));count++;}
 static void Main(){
 var s=synchronizationService;var p=GameManager.Instance.player;var w=UiManager.Instance.encounterWindows;
 var c=new OpenChest();bool claim;
 Check(!OnTriggerStay_Prefix(p.transform,c,out claim)&&!claim);
 MyTime.time=2;Check(!OnTriggerStay_Prefix(new Collider(),c,out claim));
 w.activeEncounterWindow=new();Check(!OnTriggerStay_Prefix(p.transform,c,out claim));w.activeEncounterWindow=null;
 Check(OnTriggerStay_Prefix(p.transform,c,out claim)&&claim);
 OnTriggerStay_Postfix(c,claim);Check(s.reports==0);
 p.isTeleporting=Plugin.Instance.IS_MANUAL_INVINCIBLE=true;
 w.Add(EEncounter.Chest);c.activeInHierarchy=false;OnTriggerStay_Postfix(c,claim);
 Check(s.reports==1&&!OnTriggerStay_Prefix(p.transform,c,out claim));
 w.Add(EEncounter.Shrine);Check(w.next.Count==0&&w.rewardQueue.Count==2);
 p.input=false;LateUpdate_Prefix(w);Check(w.shown.Count==0);
 p.input=true;LateUpdate_Prefix(w);LateUpdate_Prefix(w);Check(w.shown.SequenceEqual(new[]{EEncounter.Chest}));
 w.encounterInProgress=false;LateUpdate_Prefix(w);w.encounterInProgress=false;LateUpdate_Prefix(w);
 Check(w.shown.SequenceEqual(new[]{EEncounter.Chest,EEncounter.Shrine})&&w.rewardQueue.Count==0);
 Check(p.isTeleporting&&Plugin.Instance.IS_MANUAL_INVINCIBLE);
 s.loading=true;w.Add(EEncounter.Chest);Check(w.next.Count==1);s.loading=false;
 Plugin.Instance.IS_MANUAL_INVINCIBLE=false;w.Add(EEncounter.Chest);Check(w.next.Count==2);
 Plugin.Instance.IS_MANUAL_INVINCIBLE=true;s.shared=true;Check(AddEncounter_Prefix(w,EEncounter.Chest));
 p.dead=true;Check(!AddEncounter_Prefix(w,EEncounter.Chest)&&s.finished==1);
 p.dead=false;s.shared=false;s.online=false;Check(AddEncounter_Prefix(w,EEncounter.Chest));
 Check(OnTriggerStay_Prefix(p.transform,c,out claim)&&!claim);
 Console.WriteLine(count+" reward checks passed");
 }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    (d/'Program.cs').write_text(cs)
    (d/'Test.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>')
    subprocess.run(['dotnet','run','-c','Release','-p:NuGetAudit=false'],cwd=d,check=True)
