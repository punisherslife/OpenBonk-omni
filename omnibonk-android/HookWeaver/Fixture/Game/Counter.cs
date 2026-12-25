using System;
public class Counter
{
    public int NativeCalls;
    public int Work(int n){ NativeCalls++; if(n<0)throw new InvalidOperationException("fixture"); return n*2; }
    public int Work(string n){ NativeCalls++;return n.Length; }
    public int Other(int n){ NativeCalls++;return n+1; }
}
