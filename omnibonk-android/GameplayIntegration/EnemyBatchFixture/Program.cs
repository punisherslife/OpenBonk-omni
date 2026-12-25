using MemoryPack;
using OmniBonk.Common.Messages.GameNetworkMessages;
using OmniBonk.Services;
var actual=new EnemyDamageAggregator();var original=new OriginalEnemyDamageAggregator();
var expected=new List<byte[]>();var got=new List<byte[]>();var random=new Random(7283);
void E(EnemyDamagedBatch batch)=>expected.Add(MemoryPackSerializer.Serialize(batch));
void A(EnemyDamagedBatch batch)=>got.Add(MemoryPackSerializer.Serialize(batch));
for(int i=0;i<5000;i++)
{
    uint id=(uint)random.Next(1,82),owner=(uint)random.Next(1,3);
    string source="source-"+random.Next(9);
    float damage=(float)random.NextDouble()*50,proc=(float)random.NextDouble(),knock=(float)random.NextDouble()*4;
    int effect=random.Next(3),blocked=random.Next(4),element=random.Next(3),flags=random.Next(3);
    bool crit=random.Next(2)==0;
    original.Add(id,owner,source,damage,effect,blocked,proc,element,flags,knock,crit);
    actual.Add(id,owner,source,damage,effect,blocked,proc,element,flags,knock,crit);
    if(i%27==0){actual.FlushIfPending(id,A);original.FlushIfPending(id,E);}
    if(i%120==0){actual.Flush(A);original.Flush(E);}
}
actual.Flush(A);original.Flush(E);
if(got.Count!=expected.Count||got.Count==0||got.Where((x,i)=>!x.AsSpan().SequenceEqual(expected[i])).Any())
    throw new Exception("Native aggregation differs from original wire bytes");
Console.WriteLine($"PASS: 5,000 deterministic hits yielded {got.Count} byte-identical MemoryPack damage batches (native .NET Standard-compatible accumulator vs original).");
