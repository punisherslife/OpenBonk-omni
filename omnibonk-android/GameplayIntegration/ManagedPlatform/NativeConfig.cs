using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading;
using UnityEngine;

namespace OmniBonk.Android
{
    internal interface IConfigStore
    {
        string Read(string key);
        void Write(string key,string value);
        void Save();
    }

    internal sealed class PlayerPrefsConfigStore : IConfigStore
    {
        public string Read(string key)=>PlayerPrefs.HasKey(key)?PlayerPrefs.GetString(key):null;
        public void Write(string key,string value)=>PlayerPrefs.SetString(key,value);
        public void Save()=>PlayerPrefs.Save();
    }

    public sealed class ConfigEntry<T>
    {
        private object value;
        private readonly Action<T> changed;
        private readonly object gate=new object();
        internal ConfigEntry(T initial,Action<T> changed){value=initial;this.changed=changed;}
        public T Value
        {
            get => (T)Volatile.Read(ref value);
            set {lock(gate){if(EqualityComparer<T>.Default.Equals((T)this.value,value))return;Volatile.Write(ref this.value,(object)value);changed(value);}}
        }
    }

    // Equivalent typed config entries without BepInEx's desktop filesystem
    // dependency. Native PlayerPrefs is touched only on the owning Unity thread.
    public sealed class ConfigFile
    {
        private readonly IConfigStore store;
        private readonly int mainThread;
        private readonly object gate=new object();
        private readonly Dictionary<string,string> pending=new Dictionary<string,string>();
        private readonly Dictionary<string,object> entries=new Dictionary<string,object>();
        private int dirty;
        private const string Prefix="OmniBonk.Android.Config.v1.";
        public ConfigFile():this(new PlayerPrefsConfigStore()){}
        internal ConfigFile(IConfigStore store){this.store=store;mainThread=Thread.CurrentThread.ManagedThreadId;}
        public ConfigEntry<T> Bind<T>(string section,string key,T defaultValue,string description)
        {
            if(Thread.CurrentThread.ManagedThreadId!=mainThread)throw new InvalidOperationException("Bind configuration on the Unity main thread");
            string full=Prefix+section+"."+key;
            if(entries.TryGetValue(full,out var existing))return (ConfigEntry<T>)existing;
            var raw=store.Read(full);
            T initial=Read(raw,defaultValue);
            var entry=new ConfigEntry<T>(initial,v=>{
                lock(gate){pending[full]=Convert.ToString(v,CultureInfo.InvariantCulture)??"";Volatile.Write(ref dirty,1);}
            });
            entries.Add(full,entry);
            return entry;
        }
        private static T Read<T>(string raw,T fallback)
        {
            if(raw==null)return fallback;
            try
            {
                if(typeof(T)==typeof(string))return (T)(object)raw;
                if(typeof(T)==typeof(bool)&&bool.TryParse(raw,out var b))return (T)(object)b;
                if(typeof(T)==typeof(float)&&float.TryParse(raw,NumberStyles.Float,CultureInfo.InvariantCulture,out var f)&&!float.IsNaN(f)&&!float.IsInfinity(f))return (T)(object)f;
                if(typeof(T)==typeof(int)&&int.TryParse(raw,NumberStyles.Integer,CultureInfo.InvariantCulture,out var i))return (T)(object)i;
                if(typeof(T)==typeof(uint)&&uint.TryParse(raw,NumberStyles.Integer,CultureInfo.InvariantCulture,out var u))return (T)(object)u;
            }
            catch(Exception){ }
            return fallback;
        }
        public void Save()=>FlushPending();
        internal void FlushPending()
        {
            if(Thread.CurrentThread.ManagedThreadId!=mainThread||Volatile.Read(ref dirty)==0)return;
            lock(gate)
            {
                foreach(var entry in pending)store.Write(entry.Key,entry.Value);
                store.Save();pending.Clear();Volatile.Write(ref dirty,0);
            }
        }
    }
}
