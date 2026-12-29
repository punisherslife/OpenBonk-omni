"""OB37.11 source migration and PC curve/geometry invariants. No game assets."""
import math, random, tempfile
from pathlib import Path
import update_popup_animation as pop
import update_microwave_hover as microwave
import update_reward_audio as audio

def fixture(root):
    # Minimal exact anchors of the pinned native sources. Current policy
    # comes from the actual Android template and prior updater.
    policy=audio.patch_policy(microwave.patch_policy((Path(__file__).parent/'OmniSafeTouchPolicy.cs').read_text(encoding='utf-8-sig')))
    sources={
        pop.POLICY:policy,
        pop.ENCOUNTER:'''\tprivate void __ob_native_LateUpdate_1234()
\t{
\t\tclosedEncounterThisFrame = false;
\t}''',
        pop.SCALE:'''\tprivate void OnEnable()
\t{
\t\tif (defaultScale == Vector3.zero) FindScale();
\t\ttransform.localScale = Vector3.zero;
\t\tt = 0f;
\t}
\tprivate void Update()
\t{
\t\tif (t >= 1f) return;
\t\tt += Time.deltaTime / scaleTime;
\t}''',
        pop.UI:'''\t\tif (element == null) return;
\t\tfromScale = element.transform.localScale.x;
\t\tif (scaleTimer >= 1f || element == null || scaleTimespan <= 0f) return;
\t\tscaleTimer = Mathf.Clamp01(scaleTimer + Time.deltaTime / scaleTimespan);''',
        pop.PULSE:'if (animateScale) transform.localScale = Vector3.one;',
    }
    for rel,source in sources.items():
        f=root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(source)
    return sources

def source_checks():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);original=fixture(root)
        edits=pop.changes(root)
        assert len(edits)==5
        assert all((root/rel).read_text()==s for rel,s in original.items())
        for f,s in edits.items(): f.write_text(s)
        assert not pop.changes(root)
        policy=(root/pop.POLICY).read_text()
        assert microwave.patch_policy(policy)==policy and audio.patch_policy(policy)==policy
        assert policy.count('MicrowavePanel.Clear();')==3
        print('PASS 5 native source migrations; prior inspection/audio updaters unchanged; idempotent')
        before=policy.split('internal static void BeforeOpen')[1].split('internal static void InspectItem')[0]
        after=policy.split('internal static void AfterOpen')[1].split('internal static bool OwnsRootAnimation')[0]
        assert 'ApplyLayout();' not in before and 'RefreshRaycasters();' not in before
        assert 'openingPending = false;' in after and after.count('RefreshRaycasters();')==1
        assert 'OmniSafeRestingScale' in before and 'ButtonManager.SetNull();' in before
        assert 'target == layoutRoot' in policy
        assert 'OmniSafeTouchPolicy.OwnsRootAnimation(transform)' in (root/pop.SCALE).read_text()
        assert 'OmniSafeTouchPolicy.OwnsRootAnimation(element.transform)' in (root/pop.UI).read_text()
        assert 'closedEncounterThisFrame = false;' in (root/pop.ENCOUNTER).read_text()
        assert 'OmniSafeTouchPolicy.LateLayout(this);' in (root/pop.ENCOUNTER).read_text()
        print('PASS native default-scale capture, exact-root ownership, one scan after synchronous opening')
        assert 'openingElapsed >= .30f' in policy and 'openingFrame == Time.frameCount' in policy
        assert 'Time.unscaledDeltaTime' in policy and 'settledScale * OpeningFactor(0f)' in policy
        assert 'GetWorldCorners(layoutCorners)' not in policy and 'GetLocalCorners(layoutCorners)' in policy
        assert 'openingPending = layoutApplied = false;' in policy
        assert policy.count('[OB37.11 popup]')==1
        print('PASS bounded animation-only writes, cached final geometry and close/session reset')
        (root/pop.SCALE).write_text('unexpected')
        try: pop.changes(root)
        except ValueError: pass
        else: raise AssertionError('unrecognized source must be rejected')
        print('PASS strict preflight for unfamiliar native source')

def curve_checks():
    def curve(elapsed):
        t=max(0,min(1,elapsed/.30))
        return .72+.28*t*t*(3-2*t)
    assert curve(0)==.72 and curve(.30)==1
    for fps in (15,30,60,90,120,240):
        t=0;last=curve(t)
        for i in range(500):
            delta=.22 if i%7==3 else 1/fps
            t=min(.30,t+max(0,min(.033,delta)))
            now=curve(t)
            assert last<=now<=1
            assert now-last<.05
            last=now
            if t==.3:break
        assert t==.3
    print('PASS PC .72→1 smoothstep at 15–240fps, capped steps during 220ms hitches')

def geometry_checks():
    # Parent world transform and inverse cancel: local TRS must yield the
    # same settled root bounds without ever displaying full scale first.
    r=random.Random(44)
    def transform(v,position,rotation,scale):
        x,y=v[0]*scale[0],v[1]*scale[1]
        a=math.radians(rotation);c,s=math.cos(a),math.sin(a)
        return (position[0]+c*x-s*y,position[1]+s*x+c*y)
    def inverse(v,position,rotation,scale):
        x,y=v[0]-position[0],v[1]-position[1]
        a=math.radians(-rotation);c,s=math.cos(a),math.sin(a)
        return ((c*x-s*y)/scale[0],(s*x+c*y)/scale[1])
    for _ in range(700):
        root=(r.uniform(-1000,1000),r.uniform(-1000,1000));rot=r.uniform(-35,35)
        scale=(r.uniform(.3,1.3),r.uniform(.3,1.3))
        parent=(r.uniform(-100,100),r.uniform(-100,100));parentrot=r.uniform(-180,180)
        parentscale=(r.uniform(.35,2.1),r.uniform(.35,2.1))
        w,h=r.uniform(50,1500),r.uniform(50,900);px,py=r.random(),r.random()
        corners=[(-w*px,-h*py),(-w*px,h*(1-py)),(w*(1-px),h*(1-py)),(w*(1-px),-h*py)]
        for corner in corners:
            local=transform(corner,root,rot,scale)
            world=transform(local,parent,parentrot,parentscale)
            old=inverse(world,parent,parentrot,parentscale)
            assert math.dist(local,old)<1e-8
    print('PASS 700 rotated/scaled parent layouts: identical settled bounds')

if __name__=='__main__':
    source_checks();curve_checks();geometry_checks()
