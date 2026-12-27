"""Regression: the reconstructed game's local visibility/indentation may differ."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import update_notification_layer as u

def fixture(modifier, indentation):
    return '''class AchievementPopup {
@private bool isAnimating;
@MOD float stayTime = 4f;
@private void Awake() { MyAchievements.A_Unlocked += OnAchievementUnlocked; }
@private void OnDestroy() { MyAchievements.A_Unlocked -= OnAchievementUnlocked; CleanupQueue(); }
@private void Show() {
@@isAnimating = true;
@@ShowNativeNotification();
@@isAnimating = false;
@}
}'''.replace('MOD',modifier).replace('@',indentation)

class SourceVariants(unittest.TestCase):
    def test_recognized_variants(self):
        for modifier in ('private','internal'):
            for indentation in ('\t','    ','        '):
                with self.subTest(modifier=modifier,indentation=repr(indentation)):
                    original=fixture(modifier,indentation)
                    new=u.patch_achievement(original)
                    self.assertIn(f'{indentation}{modifier} float stayTime = 4f;',new)
                    self.assertIn('CleanupQueue();',new)
                    self.assertIn('ShowNativeNotification();',new)
                    self.assertEqual(new.count('omniLivePopups.Add(this)'),1)
                    self.assertIn(f'{indentation*2}isAnimating = true;\n{indentation*2}RefreshOmniBonkLayer();',new)
                    self.assertIn(f'{indentation*2}isAnimating = false;\n{indentation*2}RestoreOmniBonkLayer();',new)
                    self.assertEqual(u.patch_achievement(new),new)
    def test_unknown_or_ambiguous_source(self):
        s=fixture('internal','        ')
        for bad in (s.replace('4f;','3f;'),s.replace('internal float stayTime = 4f;','internal float stayTime = 4f;\ninternal float stayTime = 4f;'),s.replace('isAnimating = true;','isAnimating = true;\nisAnimating = true;')):
            with self.assertRaises(ValueError):
                u.patch_achievement(bad)

if __name__=='__main__': unittest.main()
