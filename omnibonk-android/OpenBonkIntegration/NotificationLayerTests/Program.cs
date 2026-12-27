using System.Reflection;
using UnityEngine;
using Assets.Scripts.Saves___Serialization.Progression.Achievements;
using Assets.Scripts.Saves___Serialization.Progression.Unlocks;
int checks=0;
void Check(bool ok,string label){if(!ok)throw new Exception(label);checks++;}
void Invoke(AchievementPopup popup,string method)=>typeof(AchievementPopup).GetMethod(method,BindingFlags.Instance|BindingFlags.NonPublic).Invoke(popup,null);
(AchievementPopup popup,Canvas native) Fixture(bool withNative)
{
 var root=new GameObject();var rootCanvas=root.AddComponent<Canvas>();rootCanvas.sortingOrder=7;rootCanvas.additionalShaderChannels=AdditionalCanvasShaderChannels.TexCoord1;
 var host=new GameObject();host.transform.parent=root.transform;var popup=host.AddComponent<AchievementPopup>();
 var content=new GameObject();content.transform.parent=host.transform;popup.content=(RectTransform)content.transform;popup.content.sizeDelta=new Vector2(300,100);content.SetActive(false);
 Canvas existing=null;
 if(withNative){existing=content.AddComponent<Canvas>();existing.overrideSorting=false;existing.sortingOrder=19;existing.sortingLayerID=2;existing.additionalShaderChannels=AdditionalCanvasShaderChannels.Normal;}
 Invoke(popup,"Awake");Invoke(popup,"Start");return(popup,existing);
}
void Drain(AchievementPopup popup){while(popup.running.MoveNext()){} }
var (a,original)=Fixture(true);
AchievementPopup.SetOmniBonkForeground(true,true);
Check(original.sortingOrder==19&&!original.overrideSorting,"no changes during inactive popup");
MyAchievements.A_Unlocked?.Invoke(new MyAchievement());
Check(original.overrideSorting&&original.sortingOrder>=1001,"native canvas promoted");
Check(original.additionalShaderChannels==(AdditionalCanvasShaderChannels.Normal|AdditionalCanvasShaderChannels.TexCoord1),"root channels retained");
var priorPosition=a.content.anchoredPosition;var priorParent=a.content.parent;
AchievementPopup.SetOmniBonkForeground(false,true);
AchievementPopup.SetOmniBonkForeground(true,false);
Check(original.overrideSorting&&original.sortingOrder>=1001,"overlapping reward source holds foreground");
AchievementPopup.SetOmniBonkForeground(false,false);
Check(!original.overrideSorting&&original.sortingOrder==19&&original.sortingLayerID==2&&original.additionalShaderChannels==AdditionalCanvasShaderChannels.Normal,"restored actual initial native canvas state");
Check(priorPosition.x==a.content.anchoredPosition.x&&priorPosition.y==a.content.anchoredPosition.y&&a.content.parent==priorParent,"foreground toggle leaves native position and hierarchy");
AchievementPopup.SetOmniBonkForeground(true,true);
Check(original.overrideSorting,"opening lobby mid-animation promotes");
a.enabled=false;Invoke(a,"OnDisable");Check(!original.overrideSorting&&original.sortingOrder==19,"disable restores");
a.enabled=true;Invoke(a,"OnEnable");Check(original.overrideSorting,"enable while native animation active promotes");
Drain(a);Check(!original.overrideSorting&&!a.content.gameObject.activeSelf,"native queue drains and restores");
AchievementPopup.SetOmniBonkForeground(true,false);Invoke(a,"OnDestroy");
var (b,_)=Fixture(false);MyAchievements.A_Unlocked?.Invoke(new MyAchievement());
Check(b.content.GetComponent<Canvas>()==null,"solo native popup has no extra canvas");
AchievementPopup.SetOmniBonkForeground(false,true);
var added=b.content.GetComponent<Canvas>();Check(added!=null&&added.overrideSorting&&added.sortingOrder>=1001,"add passive child canvas when needed");
AchievementPopup.SetOmniBonkForeground(false,false);
Check(added.enabled&&!added.overrideSorting&&added.sortingOrder==0,"added canvas returns to inherited sorting");
AchievementPopup.SetOmniBonkForeground(true,true);Check(ReferenceEquals(added,b.content.GetComponent<Canvas>())&&added.overrideSorting,"reuse canvas on subsequent source; no duplicate");
Drain(b);AchievementPopup.SetOmniBonkForeground(true,false);Invoke(b,"OnDestroy");
Check(!added.overrideSorting,"destroy leaves no active promotion");
Console.WriteLine($"{checks} managed foreground lifecycle checks passed (Unity API stub fixture; actual rendering unverified).");
