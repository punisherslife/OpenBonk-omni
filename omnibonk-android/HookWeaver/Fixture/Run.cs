using System;
namespace OmniBonk.Android {public static class AndroidHookGate {public static bool Enabled;}}
public static class Entry
{
    static int checks;
    static void Check(bool value,string label){if(!value)throw new Exception("FAIL: "+label);Console.WriteLine("PASS: "+label);checks++;}
    public static void Main(){
        var c=new Counter();
        Check(c.Work(1)==2&&WorkHooks.PrefixCalls==0&&WorkHooks.PostfixCalls==0&&WorkHooks.FinalizerCalls==0,"solo calls unmodified native method");
        OmniBonk.Android.AndroidHookGate.Enabled=true;
        Check(c.Work(2)==9&&c.NativeCalls==2&&WorkHooks.LastState==2,"ref argument, native result, postfix and state passed through");
        Check(c.Work(0)==13&&c.NativeCalls==2&&WorkHooks.PostfixCalls==2,"false prefix suppresses native body but runs postfix");
        bool caught=false;try{c.Work(-1);}catch(InvalidOperationException){caught=true;}
        Check(caught&&WorkHooks.FinalizerCalls==3&&WorkHooks.PostfixCalls==2,"native exception preserved and finalizer always runs");
        Check(c.Work("abc")==3&&WorkHooks.PrefixCalls==3,"unmatched overload remains native");
        Check(c.Other(4)==10,"postfix-only wrapper returns original modified result");
        Console.WriteLine(checks+" source wrapper runtime fixture checks passed. Not Unity gameplay.");
    }
}
