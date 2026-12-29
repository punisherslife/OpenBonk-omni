#!/usr/bin/env python3
"""Apply the Android OmniBonk lobby scrim and native AchievementPopup foreground layer.

This works only on the recognized, locally prepared source anchors (including the
existing native notification queue patch). No scene assets, layout positions,
notification animation or input behavior are changed. All preflight edits are
computed before any write; backups and rollback use the user's local workspace.
"""
from pathlib import Path
import argparse, re, shutil, time

ROOT=Path('Assets/Scripts/Assembly-CSharp')


def patch(text, old, new, label):
    if text.count(new)==1:
        return text
    if text.count(old)!=1:
        raise ValueError(f'{label}: expected exact source anchor once: {old[:120]!r}')
    return text.replace(old,new,1)


def patch_lobby(text):
    pairs=[
        ('backdrop.color=Color.black;', 'backdrop.color=new Color(0f,0f,0f,0.78f);'),
        ('backdrop.enabled=true;safePanel.SetActive(true);Canvas.ForceUpdateCanvases();',
         'backdrop.enabled=true;safePanel.SetActive(true);AchievementPopup.SetOmniBonkForeground(true,true);Canvas.ForceUpdateCanvases();'),
        ('shown=false;if(backdrop!=null)backdrop.enabled=false;',
         'shown=false;AchievementPopup.SetOmniBonkForeground(true,false);if(backdrop!=null)backdrop.enabled=false;'),
        ('private void OnDestroy(){if(showingSettings)',
         'private void OnDestroy(){AchievementPopup.SetOmniBonkForeground(true,false);if(showingSettings)'),
    ]
    for old,new in pairs:
        text=patch(text,old,new,'lobby foreground')
    return text


def patch_policy(text):
    pairs=[
        ('            if (SelectionArrow.Instance != null) SelectionArrow.Instance.Hide();\n        }\n        RefreshRaycasters();',
         '            if (SelectionArrow.Instance != null) SelectionArrow.Instance.Hide();\n        }\n        AchievementPopup.SetOmniBonkForeground(false, Enabled && InMultiplayer && rewardRoot != null);\n        RefreshRaycasters();'),
        ('        if (!ReferenceEquals(owner, encounterOwner)) return;\n        MicrowavePanel.Clear();',
         '        if (!ReferenceEquals(owner, encounterOwner)) return;\n        AchievementPopup.SetOmniBonkForeground(false,false);\n        MicrowavePanel.Clear();'),
        ('    internal static void ClearSession()\n    {\n        MicrowavePanel.Clear();',
         '    internal static void ClearSession()\n    {\n        AchievementPopup.SetOmniBonkForeground(false,false);\n        MicrowavePanel.Clear();'),
    ]
    for index,(old,new) in enumerate(pairs):
        if index==0:
            # OB37.11 keeps the notification promotion but delays discovery
            # until after the native popup exists. Do not undo that change.
            upgraded=new.replace('        RefreshRaycasters();',
                '        // Open is synchronous. Rebuild the canvas cache once after native\n'
                '        // controls exist, rather than scanning the inactive UI first.\n'
                '        rewardRaycasters.Clear();')
            if upgraded in text:
                if text.count(upgraded)!=1 or old in text or new in text:
                    raise ValueError('reward foreground: ambiguous popup animation source')
                continue
        text=patch(text,old,new,'reward foreground')
    return text


NATIVE_LAYER=r'''
	// Only the passive notification content is promoted above our overlay. The
	// game's native queue, animation, anchors, hierarchy and graphics stay intact.
	private static readonly HashSet<AchievementPopup> omniLivePopups=new HashSet<AchievementPopup>();
	private static bool omniLobbyForeground,omniRewardForeground;
	private Canvas omniLayerCanvas;
	private bool omniLayerPromoted,omniLayerAdded,omniOriginalEnabled,omniOriginalOverride,omniLayerLogged;
	private int omniOriginalOrder,omniOriginalSortingLayer;
	private AdditionalCanvasShaderChannels omniOriginalChannels;

	internal static void SetOmniBonkForeground(bool lobby,bool enabled)
	{
		if (lobby) { if (omniLobbyForeground==enabled) return; omniLobbyForeground=enabled; }
		else { if (omniRewardForeground==enabled) return; omniRewardForeground=enabled; }
		// Event-driven: opening/closing an overlay can happen during a native
		// notification. No per-frame FindObjectOfType or scene-wide sort changes.
		foreach (var popup in omniLivePopups) if (popup!=null) popup.RefreshOmniBonkLayer();
	}

	private void RefreshOmniBonkLayer()
	{
		if (!(omniLobbyForeground||omniRewardForeground)||!isAnimating||content==null||!isActiveAndEnabled||!content.gameObject.activeInHierarchy)
		{
			RestoreOmniBonkLayer();
			return;
		}
		if (omniLayerPromoted) return;
		try
		{
			var existing=content.GetComponent<Canvas>();
			var parentCanvas=content.parent==null?null:content.parent.GetComponentInParent<Canvas>(true);
			var root=parentCanvas!=null?parentCanvas.rootCanvas:existing!=null?existing.rootCanvas:null;
			if (root==null) return; // A non-UI test object needs no canvas.
			omniLayerCanvas=existing!=null?existing:content.gameObject.AddComponent<Canvas>();
			omniLayerAdded=existing==null||omniLayerAdded;
			omniOriginalEnabled=omniLayerCanvas.enabled;
			omniOriginalOverride=omniLayerCanvas.overrideSorting;
			omniOriginalOrder=omniLayerCanvas.sortingOrder;
			omniOriginalSortingLayer=omniLayerCanvas.sortingLayerID;
			omniOriginalChannels=omniLayerCanvas.additionalShaderChannels;
			// Mark before changing any fields, so exceptions cannot leave partial state.
			omniLayerPromoted=true;
			omniLayerCanvas.enabled=true;
			omniLayerCanvas.overrideSorting=true;
			omniLayerCanvas.additionalShaderChannels=omniOriginalChannels|root.additionalShaderChannels;
			// Match (or exceed) our Default-layer lobby canvas, sortingOrder 1000.
			int layer=SortingLayer.GetLayerValueFromID(root.sortingLayerID)>=SortingLayer.GetLayerValueFromID(0)?root.sortingLayerID:0;
			if (omniOriginalOverride&&SortingLayer.GetLayerValueFromID(omniOriginalSortingLayer)>SortingLayer.GetLayerValueFromID(layer)) layer=omniOriginalSortingLayer;
			omniLayerCanvas.sortingLayerID=layer;
			omniLayerCanvas.sortingOrder=Mathf.Max(1001,Mathf.Max(root.sortingOrder,omniOriginalOrder));
			if (!omniLayerLogged)
			{
				omniLayerLogged=true;
				Debug.Log("[OmniBonk] Achievement foreground: native root mode="+root.renderMode+", order="+omniLayerCanvas.sortingOrder);
			}
			// A nested canvas deliberately has no GraphicRaycaster, no new input
			// surface, no transform changes and no independent animation.
		}
		catch (System.Exception ex)
		{
			RestoreOmniBonkLayer();
			Debug.LogWarning("[OmniBonk] Achievement foreground: "+ex.GetType().Name);
		}
	}

	private void RestoreOmniBonkLayer()
	{
		if (!omniLayerPromoted) return;
		omniLayerPromoted=false;
		if (omniLayerCanvas!=null)
		{
			omniLayerCanvas.sortingLayerID=omniOriginalSortingLayer;
			omniLayerCanvas.sortingOrder=omniOriginalOrder;
			omniLayerCanvas.additionalShaderChannels=omniOriginalChannels;
			// If this component was added by us, keeping it as an inherited-sort
			// child avoids a pending-Destroy race between back-to-back notifications.
			// It is reclaimed with native content. A native canvas is restored exactly.
			omniLayerCanvas.overrideSorting=omniLayerAdded?false:omniOriginalOverride;
			omniLayerCanvas.enabled=omniLayerAdded||omniOriginalEnabled;
		}
	}

	private void OnEnable() { RefreshOmniBonkLayer(); }
	private void OnDisable() { RestoreOmniBonkLayer(); }
'''


def native_line(text, pattern, label):
    matches=list(re.finditer(pattern,text,re.MULTILINE))
    if len(matches)!=1:
        raise ValueError(f'{label}: expected exactly one matching source line')
    return matches[0].group(0)


def patch_achievement(text):
    # The private Android reconstruction may expose these existing fields as
    # internal for native access. Preserve both the modifier and indentation.
    field=native_line(text,r'^[ \t]*(?:private|internal) float stayTime = 4f;[ \t]*$', 'native achievement timing')
    opening=native_line(text,r'^[ \t]*isAnimating = true;[ \t]*$', 'native achievement opening')
    closing=native_line(text,r'^[ \t]*isAnimating = false;[ \t]*$', 'native achievement closing')
    def indent(line):
        return line[:len(line)-len(line.lstrip(' \t'))]
    pairs=[
        (field,field+'\n'+NATIVE_LAYER),
        ('private void Awake() { MyAchievements.A_Unlocked += OnAchievementUnlocked; }',
         'private void Awake() { MyAchievements.A_Unlocked += OnAchievementUnlocked; omniLivePopups.Add(this); }'),
        ('private void OnDestroy() { MyAchievements.A_Unlocked -= OnAchievementUnlocked;',
         'private void OnDestroy() { MyAchievements.A_Unlocked -= OnAchievementUnlocked; omniLivePopups.Remove(this); RestoreOmniBonkLayer();'),
        (opening,opening+'\n'+indent(opening)+'RefreshOmniBonkLayer();'),
        (closing,closing+'\n'+indent(closing)+'RestoreOmniBonkLayer();'),
    ]
    for old,new in pairs:
        text=patch(text,old,new,'native achievement foreground')
    return text


def changes(workspace):
    if (workspace/'Temp/UnityLockfile').exists():
        raise ValueError('Close Unity before updating the workspace.')
    result={}
    for name,fn in [('OmniBonkAndroidLobby.cs',patch_lobby),('OmniSafeTouchPolicy.cs',patch_policy),('AchievementPopup.cs',patch_achievement)]:
        path=workspace/ROOT/name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f'Missing/ambiguous source: {path}')
        old=path.read_text(encoding='utf-8-sig');new=fn(old)
        if new!=old:
            result[path]=new
    return result


def apply(workspace,check=False):
    root=workspace.expanduser().resolve()
    edits=changes(root)
    if check:
        print(f'Achievement foreground preflight passed ({len(edits)} source files). No files written.');return
    if not edits:
        print('Achievement foreground already installed.');return
    backup=root.parent/f'omni-notification-layer-backup-{time.time_ns()}'
    for path in edits:
        b=backup/path.relative_to(root);b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,b)
    try:
        for path,text in edits.items():
            path.write_text(text,encoding='utf-8')
    except Exception:
        for path in edits:
            shutil.copy2(backup/path.relative_to(root),path)
        raise
    print(f'Achievement foreground installed ({len(edits)} sources). Backup: {backup}')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('workspace',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args();apply(a.workspace,a.check)
