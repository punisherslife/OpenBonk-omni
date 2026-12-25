using System;
public class Counter
{
    public int NativeCalls;
    public int Work(int n)
{
    if (!global::OmniBonk.Android.AndroidHookGate.Enabled)
    {
        return __ob_native_Work_69(n);
    }

    int __ob_result = default;
    int __ob_state = default;
    bool __ob_run = true;
    System.Exception __ob_error = null;
    try
    {
        __ob_run = global::WorkHooks.Prefix(ref n, ref __ob_result, out __ob_state);
        if (__ob_run)
            __ob_result = __ob_native_Work_69(n);
        global::WorkHooks.Postfix(ref __ob_result, __ob_state);
    }
    catch (System.Exception __ob_caught)
    {
        __ob_error = __ob_caught;
    }

    global::WorkHooks.Finalizer(__ob_state);
    if (__ob_error != null)
        System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(__ob_error).Throw();
    return __ob_result;
}
private int __ob_native_Work_69(int n)
{
    NativeCalls++;
    if (n < 0)
        throw new InvalidOperationException("fixture");
    return n * 2;
}
    public int Work(string n){ NativeCalls++;return n.Length; }
    public int Other(int n)
{
    if (!global::OmniBonk.Android.AndroidHookGate.Enabled)
    {
        return __ob_native_Other_245(n);
    }

    int __ob_result = default;
    bool __ob_run = true;
    if (__ob_run)
        __ob_result = __ob_native_Other_245(n);
    global::WorkHooks.OtherPostfix(ref __ob_result);
    return __ob_result;
}
private int __ob_native_Other_245(int n)
{
    NativeCalls++;
    return n + 1;
}
}
