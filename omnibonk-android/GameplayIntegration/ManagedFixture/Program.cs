using MonoMod.Utils;
using OmniBonk.Android;
int count=0;void Check(bool ok,string s){if(!ok)throw new Exception(s);Console.WriteLine("PASS: "+s);count++;}
var x=new Child();var d=DynamicData.For(x);Check(d.Get<uint?>("ownerId")==null,"missing sidecar owner returns null");d.Set("ownerId",4u);Check(DynamicData.For(x).Get<uint?>("ownerId")==4,"nullable original owner tag survives across access");d.Set("rarity",5);Check(x.GetRarity()==5,"existing private inherited field modified, not shadowed by sidecar");d.Set("Counter",8);Check(d.Get<int>("Counter")==8,"private existing property read and write");d.Data.Clear();Check(d.Get<uint?>("ownerId")==null&&x.GetRarity()==5,"pooled object's tags cleared without altering native field");Check(DynamicData.For(new Child()).Get<uint?>("ownerId")==null,"distinct instance keeps separate tags");var twinA=new EqualByValue();var twinB=new EqualByValue();
Check(NativeReferenceIdentity.Of(null)==IntPtr.Zero,"null uses original zero identity sentinel");
Check(NativeReferenceIdentity.Of(twinA)==NativeReferenceIdentity.Of(twinA),"same object retains owner identity");
Check(twinA.Equals(twinB)&&NativeReferenceIdentity.Of(twinA)!=NativeReferenceIdentity.Of(twinB),"equal-by-value objects do not share ownership");
var identities=new IntPtr[128];System.Threading.Tasks.Parallel.For(0,identities.Length,i=>identities[i]=NativeReferenceIdentity.Of(twinA));
Check(identities.All(i=>i==identities[0]),"concurrent lookups return same identity");
var kept=Enumerable.Range(0,1000).Select(_=>new object()).ToArray();
Check(kept.Select(NativeReferenceIdentity.Of).Distinct().Count()==kept.Length,"identity assignment never aliases live objects");
int depth=0,opens=0,closes=0;var iterator=new ScopedEnumerator<int>(Sequence().GetEnumerator(),()=>{opens++;return ++depth;},state=>{if(state!=depth)throw new Exception("bad scope");depth--;closes++;});
IEnumerable<int> Sequence(){if(depth!=1)throw new Exception("no attribution");yield return 7;if(depth!=1)throw new Exception("no resumed attribution");yield return 8;throw new InvalidOperationException("native iterator");}
Check(iterator.MoveNext()&&(int)iterator.Current==7&&depth==0,"scope is closed before yielding first frame");
Check(iterator.MoveNext()&&(int)iterator.Current==8&&depth==0,"scope reacquired only when resuming original iterator");
bool thrown=false;try{iterator.MoveNext();}catch(InvalidOperationException){thrown=true;}Check(thrown&&depth==0&&opens==closes,"iterator exception cannot leak global attribution");
iterator.Dispose();
var complete=new ScopedEnumerator<int>(new[]{1}.GetEnumerator(),()=>++depth,_=>depth--);
Check(complete.MoveNext()&&!complete.MoveNext()&&depth==0,"completed iterator closes last scope");
Console.WriteLine(count+" managed data and coroutine fixture checks passed.");
class Base {private int rarity=1;public int GetRarity()=>rarity;}class Child:Base{private int Counter{get;set;}}

class EqualByValue { public override bool Equals(object? other)=>other is EqualByValue; public override int GetHashCode()=>1; }
