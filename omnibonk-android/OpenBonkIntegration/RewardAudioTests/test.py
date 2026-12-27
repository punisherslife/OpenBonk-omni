import runpy,re,sys
from pathlib import Path
repo=Path(sys.argv[1]);out=Path(__file__).parent
policy=(repo/'OpenBonkIntegration/OmniSafeTouchPolicy.cs').read_text();m=runpy.run_path(str(repo/'OpenBonkIntegration/update_reward_audio.py'))
assert m['patch_policy'](policy)==policy
base=policy.replace(m['HELPER'],'');assert m['patch_policy'](base)==policy
assert m['patch_player'](m['OLD'])==m['NEW'];assert m['patch_player'](m['NEW'])==m['NEW']
try:m['patch_player']('unexpected')
except ValueError:pass
else:raise AssertionError('Accepted unknown player source')
# Compile the actual two source methods in a tiny state fixture.
def method(name):
 start=policy.index('    internal static bool '+name+'(');end=policy.index('{',start);depth=1;end+=1
 while depth:
  c=policy[end];depth+=int(c=='{')-int(c=='}');end+=1
 return policy[start:end]
(out/'Methods.cs').write_text('internal static class OmniSafeTouchPolicy { public static bool HideRewardEffects;\n'+method('SetRewardEffect')+'\n'+method('SetPlayerLevelupEffect')+'\n}')
print('canonical helper and native call updater preflight/idempotence/unknown rejection passed')
