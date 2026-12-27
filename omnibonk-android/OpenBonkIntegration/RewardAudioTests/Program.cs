public enum ParticleSystemStopBehavior{StopEmittingAndClear}
public class Transform{public Transform parent;public bool IsChildOf(Transform p){for(var t=parent;t!=null;t=t.parent)if(t==p)return true;return false;}}
public class GameObject{public readonly Transform transform=new();public bool active;public ParticleSystem[] particles;public void SetActive(bool value)=>active=value;public T[] GetComponentsInChildren<T>(bool includeInactive)=>particles.Cast<T>().ToArray();}
public class ParticleSystem{public readonly GameObject gameObject=new();public bool stopped;public void Stop(bool children,ParticleSystemStopBehavior how)=>stopped=true;}
public class AudioSource{public readonly Transform transform=new();}
public static class Program{
    public static void Main(){int checks=0;void Check(bool ok,string name){if(!ok)throw new Exception(name);Console.WriteLine("PASS "+name);checks++;}
        var root=new ParticleSystem();var child=new ParticleSystem();root.gameObject.particles=new[]{root,child};var sound=new AudioSource();sound.transform.parent=root.gameObject.transform;
        OmniSafeTouchPolicy.HideRewardEffects=true;Check(!OmniSafeTouchPolicy.SetPlayerLevelupEffect(root,sound),"hidden reward does not run native particle Play");Check(root.gameObject.active&&root.stopped&&child.stopped,"audio ancestor active; particles stopped and cleared");
        var other=new AudioSource();root.stopped=false;child.stopped=false;Check(!OmniSafeTouchPolicy.SetPlayerLevelupEffect(root,other)&&!root.gameObject.active&&root.stopped&&child.stopped,"unrelated audio retains original effect suppression");
        OmniSafeTouchPolicy.HideRewardEffects=false;root.stopped=false;Check(OmniSafeTouchPolicy.SetPlayerLevelupEffect(root,sound)&&root.gameObject.active&&!root.stopped,"normal solo/disabled effect toggle preserves native Play");
        Check(!OmniSafeTouchPolicy.SetPlayerLevelupEffect(null,sound),"unavailable particle system guarded");Console.WriteLine($"{checks} audio behavior checks passed; managed fixture, not device audio.");
    }
}
