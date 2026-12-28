"""Actual pooled target initialization, pending HP and reward intervals against managed doubles."""
from pathlib import Path
import tempfile,sys,subprocess
root=Path(sys.argv[1])
def method(file,key):
 s=(root/(file+'.cs')).read_text();i=s.index(key);d=0
 for j in range(s.index('{',i),len(s)):
  d+=(s[j]=='{')-(s[j]=='}')
  if d==0:return s[i:j+1]
 raise ValueError(key)
def reward(file,cls):
 return 'class '+cls+'{public static TMPro.TextMeshProUGUI infoText;public static void StopCountdown(){}\n'+''.join(method('Patches/'+file,'private static IEnumerator '+key).replace('private static','public static',1) for key in ['CancelWaitForVulnerabilityAfter1sec','Wait5SecBeforeCanTakeDamageAgain'])+'}\n'
cs="""
using System.Collections;
using UnityEngine;
namespace Assets.Scripts.Actors.Player{class MyPlayer{public bool isTeleporting;public bool IsDead()=>false;}}
class GameManager{public static GameManager Instance=new();public Assets.Scripts.Actors.Player.MyPlayer player=new();}
class Plugin{public static Plugin Instance=new(),Log=new();public Plugin NetPlayersDisplayer=>this;public bool IS_MANUAL_INVINCIBLE;public static int lines;public void LogInfo(string s)=>lines++;public void Show(){}public void Hide(){}}
class UiManager{public static UiManager Instance=new();public UiManager encounterWindows=>this;public object transform=>this;}
namespace UnityEngine{
 class GameObject{public GameObject(string s){} public static void DontDestroyOnLoad(object o){}public T AddComponent<T>() where T:new()=>new();}
 class Time{public static float deltaTime=.25f,unscaledTime=1;}
 class Mathf{public static int FloorToInt(float f)=>(int)Math.Floor(f);}
 record Vector2(int x,int y);enum Color{red,white}
}
namespace TMPro{
 enum TextAlignmentOptions{Center}
 class TextMeshProUGUI{
 public bool enabled;public string text;public int fontSize;public TextAlignmentOptions alignment;public Color color;
 public TextMeshProUGUI transform=>this;public void SetParent(object t){}public TextMeshProUGUI rectTransform=>this;
 public Vector2 pivot,anchorMin,anchorMax,anchoredPosition;
 }}
class LevelupScreen{public object transform=>this;}class ChestWindowUi:LevelupScreen{}
"""+reward('LevelUpScreen','LevelUpScreenPatches')+reward('ChestWindowUI','ChestWindowUiPatches')+method('Patches/LevelUpScreen','internal static class RewardProtection')+"""
class Body{public object transform=>this;}
class Enemy{public float hp;public uint id;public Body target=new();public object transform=>this;}
class DynamicData{Enemy e;public static DynamicData For(Enemy e)=>new(){e=e};public T Get<T>(string k)=>(T)(object)e.id;}
class TargetSwitcherManager{public static void Register(Test t){}}
record EnemyMaxHpScaled(uint Id,float Hp);
class BossDiagnostics{public static bool IsBoss(Enemy e)=>false;public static void LogEvent(params object[] o){}}
class Test{
 Enemy enemy; DynamicData enemyData;object enemyTransform;uint currentTargetNetplayId;(object transform,Body rigidBody)currentTarget;
 void ResetTimer(){}void PickACloseTarget(){var b=new Body();currentTarget=(b,b);currentTargetNetplayId=9;}
 int obHeldCount,obAppliedCount;float obNextHpReport;
 Dictionary<uint,float> pendingRescaledHp=new();Test enemyManagerService=>this;
 Enemy GetEnemyById(uint id)=>null;void ApplyRescaledHp(Enemy e,float hp)=>e.hp=hp;
"""+method('Scripts/Enemies/TargetSwitcher','public uint StartSwitching')+method('Services/SynchronizationService','private void OnReceivedEnemyMaxHpScaled')+method('Services/SynchronizationService','private void ApplyPendingRescaledHp')+"""
 static int count;static void Check(bool v){if(!v)throw new Exception("case "+(count+1));count++;}
 static int Run(IEnumerator e){int i=0;while(e.MoveNext()&&i<100)i++;return i;}
 static void Main(){
 var t=new Test();var e=new Enemy{id=42};var body=e.target;
 Check(t.StartSwitching(e)==42&&e.target==body&&t.currentTarget.rigidBody==body);
 e.target=new();e.id=3;Check(t.StartSwitching(e)==3&&e.target==t.currentTarget.rigidBody);
 Check(t.StartSwitching(e,true)==9&&e.target==t.currentTarget.rigidBody);
 for(uint i=1;i<=6157;i++)t.OnReceivedEnemyMaxHpScaled(new(i,i+1));
 Check(t.pendingRescaledHp.Count==6157&&Plugin.lines==1);
 for(uint i=6157;i>0;i--){t.ApplyPendingRescaledHp(i,e);if(e.hp!=i+1)throw new Exception();}
 Check(t.obAppliedCount==6157&&t.pendingRescaledHp.Count==0);
 Time.unscaledTime=11;t.OnReceivedEnemyMaxHpScaled(new(7,48));Check(Plugin.lines==2);
 var p=GameManager.Instance.player;var l=new LevelupScreen();var c=new ChestWindowUi();
 Check(Run(LevelUpScreenPatches.Wait5SecBeforeCanTakeDamageAgain(l))==20&&!p.isTeleporting);
 Check(Run(ChestWindowUiPatches.Wait5SecBeforeCanTakeDamageAgain(c))==20&&!p.isTeleporting);
 Check(Run(LevelUpScreenPatches.CancelWaitForVulnerabilityAfter1sec(l))==4&&!p.isTeleporting);
 Time.deltaTime=.15f;Check(Run(ChestWindowUiPatches.CancelWaitForVulnerabilityAfter1sec())==2&&!p.isTeleporting);
 var old=LevelUpScreenPatches.CancelWaitForVulnerabilityAfter1sec(l);old.MoveNext();
 var fresh=ChestWindowUiPatches.Wait5SecBeforeCanTakeDamageAgain(c);fresh.MoveNext();
 Check(!old.MoveNext()&&p.isTeleporting);((IDisposable)fresh).Dispose();Check(!p.isTeleporting);
 var lost=LevelUpScreenPatches.Wait5SecBeforeCanTakeDamageAgain(l);lost.MoveNext();LevelUpScreenPatches.infoText=null;Check(!lost.MoveNext()&&!p.isTeleporting);
 var portal=ChestWindowUiPatches.Wait5SecBeforeCanTakeDamageAgain(c);portal.MoveNext();RewardProtection.Cancel(true);Check(!portal.MoveNext()&&p.isTeleporting&&!Plugin.Instance.IS_MANUAL_INVINCIBLE);
 Console.WriteLine(count+" pooled target, HP, and live iterator checks passed");
 }}
"""
with tempfile.TemporaryDirectory() as d:
 d=Path(d);(d/'Program.cs').write_text(cs)
 (d/'T.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings><OutputType>Exe</OutputType></PropertyGroup></Project>')
 subprocess.run(['dotnet','run','-c','Release','-p:NuGetAudit=false'],cwd=d,check=True)
