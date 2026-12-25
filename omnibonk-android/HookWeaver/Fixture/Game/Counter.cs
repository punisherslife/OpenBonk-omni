using System;
public class Counter
{
    public int NativeCalls;
    public int Work(int n){ NativeCalls++; if(n<0)throw new InvalidOperationException("fixture"); return n*2; }
    public int Work(string n){ NativeCalls++;return n.Length; }
#if UNITY_ANDROID
    public bool AndroidProbe()=>true;
#endif
    public int Group(int input){NativeCalls++;if(input<0)throw new InvalidOperationException("group");return input+10;}
    public int Other(int n){ NativeCalls++;return n+1; }
}
