#!/usr/bin/env python3
from pathlib import Path
import argparse,subprocess
REV='6442264a1cee71f5057ecf1aca5fbb09e8c396e1'
def swap(s,old,new):
    if s.count(old)!=1: raise ValueError(f'Native notification anchor {old!r} count {s.count(old)}')
    return s.replace(old,new,1)
def apply(repo,check):
    assert subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()==REV
    p=repo/'unity/OpenBonk/Assets/Scripts/Assembly-CSharp/AchievementPopup.cs'
    s=p.read_text(encoding='utf-8-sig')
    s=swap(s,'private bool isAnimating;','private bool isAnimating;\n\tprivate readonly Dictionary<MyAchievement,(string title,string description)> omnibonkNotifications = new Dictionary<MyAchievement,(string title,string description)>();')
    s=swap(s,'private void OnAchievementUnlocked(MyAchievement achievement)','internal void EnqueueOmniBonkNotification(MyAchievement achievement,string title,string description)\n\t{\n\t\tomnibonkNotifications.Add(achievement,(title,description));\n\t\tOnAchievementUnlocked(achievement);\n\t}\n\n\tprivate void OnAchievementUnlocked(MyAchievement achievement)')
    s=swap(s,'if (t_title != null) t_title.text = achievement.GetDisplayName();\n\t\t\tif (t_description != null) t_description.text = achievement.GetUnlockRequirement();','bool omni = omnibonkNotifications.TryGetValue(achievement,out var notification);\n\t\t\tif (t_title != null) t_title.text = omni ? notification.title : achievement.GetDisplayName();\n\t\t\tif (t_description != null) t_description.text = omni ? notification.description : achievement.GetUnlockRequirement();')
    s=swap(s,'\t\t}\n\t\tcontent.gameObject.SetActive(false);','\t\t\tif (omni) { omnibonkNotifications.Remove(achievement); Destroy(achievement); }\n\t\t}\n\t\tcontent.gameObject.SetActive(false);')
    s=swap(s,'private void OnDestroy() { MyAchievements.A_Unlocked -= OnAchievementUnlocked; }','private void OnDestroy() { MyAchievements.A_Unlocked -= OnAchievementUnlocked; foreach(var item in omnibonkNotifications.Keys) if(item!=null) Destroy(item); omnibonkNotifications.Clear(); }')
    if not check:p.write_text(s)
    print(('Checked' if check else 'Bound')+' native achievement popup for original OmniBonk localized notifications.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkout',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args();apply(a.checkout.resolve(),a.check)
