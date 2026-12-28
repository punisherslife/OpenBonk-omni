from pathlib import Path
import tempfile, subprocess, sys
source=Path(sys.argv[1]).read_text(encoding="utf-8-sig")
def method(name):
    i=source.index(name);start=source.index('{',i);n=1
    for j in range(start+1,len(source)):
        n+=(source[j]=='{')-(source[j]=='}')
        if not n:return source[i:j+1]
    raise ValueError(name)
program='''
using System;
class Target {
 public int id;
 public bool distant;
 public object transform=new(),rigidBody=new();
}
class Enemy {public object target;}
class Sync {public bool started=true;public bool HasNetplaySessionStarted()=>started;}
class Data {public uint Id;public void Set(string key,uint id)=>Id=id;}
class Switcher {
 Enemy enemy=new();Sync synchronizationService=new();Data enemyData=new();
 (object transform, object rigidBody) currentTarget;
 uint currentTargetNetplayId;
 float timer=0,delay=1;
 Target candidate;
 bool CanSwitch()=>candidate!=null&&!candidate.distant;
 void PickANewTarget(){if(candidate!=null){currentTarget=(candidate.transform,candidate.rigidBody);currentTargetNetplayId=(uint)candidate.id;}}
 void ResetTimer(){timer=0;}
 '''+method('internal void Tick(float deltaTime)')+'''
 public static int Main(){
 int n=0;
 void Check(bool v,string label){if(!v)throw new Exception(label);Console.WriteLine("PASS "+label);n++;}
 var a=new Target{id=1};var b=new Target{id=2,distant=true};var s=new Switcher();
 s.currentTarget=(a.transform,a.rigidBody);s.currentTargetNetplayId=1;s.enemy.target=a.rigidBody;s.enemyData.Id=1;s.candidate=b;
 s.Tick(1);Check(s.currentTargetNetplayId==1&&s.enemyData.Id==1&&s.enemy.target==a.rigidBody,"out-of-range target preserves identity and actual Rigidbody");
 b.distant=false;s.Tick(1);Check(s.currentTargetNetplayId==2&&s.enemyData.Id==2&&s.enemy.target==b.rigidBody,"in-range target commits");
 s.candidate=new Target{id=3,rigidBody=null};s.Tick(1);Check(s.currentTargetNetplayId==2&&s.enemy.target==b.rigidBody,"unresolved candidate cannot replace live target");
 s.candidate=a;s.synchronizationService.started=false;s.Tick(1);Check(s.currentTargetNetplayId==2,"no targeting outside started match");
 Console.WriteLine($"{n} target switch checks passed.");return 0;
 }
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d);(p/'Program.cs').write_text(program);(p/'T.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><OutputType>Exe</OutputType></PropertyGroup></Project>')
 subprocess.run(['dotnet','run','-c','Release','-p:NuGetAudit=false'],cwd=d,check=True)
