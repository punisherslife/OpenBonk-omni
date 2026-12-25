using System;
[HarmonyPatch(typeof(Counter))]
public static class WorkHooks
{
    public static int PrefixCalls,PostfixCalls,FinalizerCalls,LastState;
    [HarmonyPrefix,HarmonyPatch(nameof(Counter.Work),typeof(int))]
    public static bool Prefix(ref int n,ref int __result,out int __state){PrefixCalls++;__state=n;if(n==0){__result=10;return false;}if(n>0)n++;return true;}
    [HarmonyPostfix,HarmonyPatch(nameof(Counter.Work),new Type[]{typeof(int)})]
    public static void Postfix(ref int __result,int __state){PostfixCalls++;LastState=__state;__result+=3;}
    [HarmonyFinalizer,HarmonyPatch(nameof(Counter.Work),new Type[]{typeof(int)})]
    public static void Finalizer(int __state){FinalizerCalls++;LastState=__state;}
    [HarmonyPostfix,HarmonyPatch(nameof(Counter.Other))]
    public static void OtherPostfix(ref int __result){__result*=2;}
}
[AttributeUsage(AttributeTargets.Class|AttributeTargets.Method,AllowMultiple=true)]public class HarmonyPatch:Attribute{public HarmonyPatch(Type t){} public HarmonyPatch(Type t,string name){} public HarmonyPatch(string name,params Type[] overload){} }
public class HarmonyPrefix:Attribute{}public class HarmonyPostfix:Attribute{}public class HarmonyFinalizer:Attribute{}

[HarmonyPatch(typeof(Counter),nameof(Counter.Group))]
internal static class GroupScope
{
    internal static int Depth,Opened,Closed,LastState;
    [HarmonyPrefix] private static void Open(out int __state){__state=++Depth;Opened++;}
    [HarmonyFinalizer] private static void Close(int __state){LastState=__state;Depth--;Closed++;}
}
[HarmonyPatch(typeof(Counter),nameof(Counter.Group))]
internal static class GroupRules
{
    internal static int LastState;
    [HarmonyPrefix] internal static bool Prefix(int input,out int __state){__state=input;return input!=0;}
    [HarmonyPostfix] private static void Postfix(int __state,ref int __result){LastState=__state;__result+=100;}
}
