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
[AttributeUsage(AttributeTargets.Class|AttributeTargets.Method,AllowMultiple=true)]public class HarmonyPatch:Attribute{public HarmonyPatch(Type t){} public HarmonyPatch(string name,params Type[] overload){} }
public class HarmonyPrefix:Attribute{}public class HarmonyPostfix:Attribute{}public class HarmonyFinalizer:Attribute{}
