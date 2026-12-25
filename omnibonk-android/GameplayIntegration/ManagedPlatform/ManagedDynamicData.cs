using System;
using System.Collections.Generic;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Collections.Concurrent;

// AOT-compatible subset of MonoMod.Utils.DynamicData actually used by the
// original OmniBonk gameplay code. Maintains native fields/properties AND
// per-object sidecar tags. No Reflection.Emit or arbitrary code generation.
// Preserve reflected native members in Unity's IL2CPP build.
namespace MonoMod.Utils
{
    public sealed class DynamicData
    {
        static readonly ConditionalWeakTable<object,DynamicData> instances=new ConditionalWeakTable<object,DynamicData>();
        static readonly ConcurrentDictionary<Type,Dictionary<string,MemberInfo>> memberCache=new ConcurrentDictionary<Type,Dictionary<string,MemberInfo>>();
        readonly WeakReference<object> target;
        readonly Dictionary<string,MemberInfo> members;
        public Dictionary<string,object> Data{get;}=new Dictionary<string,object>();
        private DynamicData(object value){target=new WeakReference<object>(value);members=memberCache.GetOrAdd(value.GetType(),Discover);}
        public static DynamicData For(object value){if(value==null)throw new ArgumentNullException(nameof(value));return instances.GetValue(value,v=>new DynamicData(v));}
        static Dictionary<string,MemberInfo> Discover(Type t){
            var result=new Dictionary<string,MemberInfo>(StringComparer.Ordinal);
            for(var current=t;current!=null;current=current.BaseType){
                const BindingFlags flags=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly;
                foreach(var field in current.GetFields(flags))if(!result.ContainsKey(field.Name))result.Add(field.Name,field);
                foreach(var p in current.GetProperties(flags))if(p.GetIndexParameters().Length==0&&!result.ContainsKey(p.Name))result.Add(p.Name,p);
            }return result;
        }
        private object Target(){if(!target.TryGetTarget(out var value))throw new ObjectDisposedException("DynamicData target");return value;}
        public T Get<T>(string name){
            object value;
            if(members.TryGetValue(name,out var info)){
                if(info is FieldInfo f)value=f.GetValue(Target());
                else if(info is PropertyInfo p&&p.CanRead)value=p.GetValue(Target(),null);
                else throw new MissingMemberException(name);
            }else if(!Data.TryGetValue(name,out value))return default(T);
            return value==null?default(T):(T)value;
        }
        public void Set(string name,object value){
            if(members.TryGetValue(name,out var info)){
                if(info is FieldInfo f){f.SetValue(Target(),value);return;}
                if(info is PropertyInfo p&&p.CanWrite){p.SetValue(Target(),value,null);return;}
                throw new MissingMemberException(name);
            }Data[name]=value;
        }
    }
}
