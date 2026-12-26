#if (UNITY_ANDROID && !UNITY_EDITOR) || OMNIBONK_COMPILE_DIAGNOSTICS
using System;
using System.Net;
using System.Collections.Generic;
using UnityEngine.Localization.Components;
using System.Net.Sockets;
using OmniBonk.Direct;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

// Direct-IP adaptation of OmniBonk's native button style and original 500x785 lobby scaffold.
// Original UI reference: CEOYap/omnibonk 605a788ba27ab3d2895998182d72c0a5f9ab924a,
// src/plugin/Patches/MainMenu.cs, src/plugin/Helpers/ButtonStyle.cs and unity-ui/Assets/Editor/ScaffoldLobbyPanel.cs.
// The original networking adapter and lobby handoff remain unchanged.
internal sealed class OmniBonkAndroidLobby : MonoBehaviour
{
    private static Func<DirectSession,bool> enterGameLobby;
    private static Func<string> playerName;
    private static Func<bool> sharedExperience;
    private MainMenu menu;
    private DirectSession session;
    private GameObject canvasObject, safePanel, form, waiting, openerRoot;
    private Button opener, playButton, hostButton, joinButton, backButton;
    private Navigation savedPlayNavigation;
    private RectTransform card;
    private Window lobbyWindow;
    private readonly List<(CanvasGroup group,float alpha,bool interactable,bool raycasts)> hidden = new List<(CanvasGroup,float,bool,bool)>();
    private TMP_InputField hostPort, joinAddress, joinSecret;
    private TextMeshProUGUI status, inviteText;
    private string invite;
    private bool shown;
    private float joinDeadline;
    private bool localHost;
    private Rect lastSafe;
    private GameObject safeSettings;
    private TextMeshProUGUI title, subtitle, xValue, yValue, scaleValue;
    private Button safeButton, enabledButton, effectsButton, groupButton, resetButton;
    private Slider xSlider, ySlider, scaleSlider;
    private bool showingSettings, editChest;
    private int lastWidth, lastHeight;

    // The full port must register from a bootstrapped game-session adapter.
    // The delegate takes ownership of a verified ready DirectSession only when
    // it returns true. It must start the native character/map-selection lobby.
    internal static void Register(Func<DirectSession,bool> enter, Func<string> getPlayerName, Func<bool> getSharedExperience=null)
    {
        enterGameLobby = enter ?? throw new ArgumentNullException(nameof(enter));
        playerName = getPlayerName ?? throw new ArgumentNullException(nameof(getPlayerName));
        sharedExperience=getSharedExperience;
        var currentMenu=UnityEngine.Object.FindObjectOfType<MainMenu>(true);
        if(currentMenu!=null)Attach(currentMenu);
    }

    internal static void Attach(MainMenu menu)
    {
        if (enterGameLobby == null || menu == null || menu.GetComponent<OmniBonkAndroidLobby>() != null) return;
        menu.gameObject.AddComponent<OmniBonkAndroidLobby>();
    }

    private void Start()
    {
        menu = GetComponent<MainMenu>();
        if (menu == null || menu.btnPlay == null || enterGameLobby == null) { enabled = false; return; }
        // Match OmniBonk's native MainMenu clone, not a floating screen-space button.
        var play = menu.btnPlay.transform;
        var column = play.parent;
        opener = ClonePlayButton(column, "OmniBonk", Show, false);
        if (opener == null) { enabled = false; return; }
        openerRoot=opener.GetComponentInParent<OmniBonkNativeLobbyButton>().gameObject;
        openerRoot.transform.SetSiblingIndex(play.GetSiblingIndex() + 1);
        var playRect = play as RectTransform;
        var openerRect = openerRoot.transform as RectTransform;
        if (column.GetComponent<VerticalLayoutGroup>() == null && playRect != null && openerRect != null)
        {
            // Some Android layouts omit the original column layout. Use the actual PLAY rect.
            openerRect.anchorMin=playRect.anchorMin; openerRect.anchorMax=playRect.anchorMax;
            openerRect.pivot=playRect.pivot;
            openerRect.anchoredPosition=playRect.anchoredPosition-Vector2.up*(Mathf.Max(playRect.rect.height,openerRect.rect.height)*1.15f);
        }
        playButton=menu.btnPlay.GetButton();
        if (playButton != null)
        {
            savedPlayNavigation=playButton.navigation;
            var pn=savedPlayNavigation;
            if (pn.mode==Navigation.Mode.Automatic) { pn.selectOnUp=playButton.FindSelectableOnUp();pn.selectOnLeft=playButton.FindSelectableOnLeft();pn.selectOnRight=playButton.FindSelectableOnRight(); }
            pn.mode=Navigation.Mode.Explicit;pn.selectOnDown=opener;playButton.navigation=pn;
            var on=opener.navigation;on.mode=Navigation.Mode.Explicit;on.selectOnUp=playButton;on.selectOnDown=null;opener.navigation=on;
        }

        // The original OmniBonk lobby owns an independent ROOT canvas. Parenting this
        // to MainMenu distorted the overlay to a narrow strip on the actual device.
        canvasObject = new GameObject("MTLobbyCanvas", typeof(RectTransform),typeof(Canvas),typeof(CanvasScaler),typeof(GraphicRaycaster));
        var canvas=canvasObject.GetComponent<Canvas>();canvas.renderMode=RenderMode.ScreenSpaceOverlay;canvas.sortingOrder=1000;
        var scaler=canvasObject.GetComponent<CanvasScaler>();scaler.uiScaleMode=CanvasScaler.ScaleMode.ScaleWithScreenSize;
        scaler.referenceResolution=new Vector2(1920,1080);scaler.screenMatchMode=CanvasScaler.ScreenMatchMode.MatchWidthOrHeight;scaler.matchWidthOrHeight=1f;
        var safe=RectChild(canvasObject.transform,"Display safe area");RefreshSafeArea(safe);
        safePanel=RectChild(safe,"MTLobbyPanel").gameObject;Stretch((RectTransform)safePanel.transform);
        safePanel.AddComponent<Image>().color=new Color(0f,0f,0f,.78f);
        safePanel.SetActive(false);

        // Palette and 500x785 geometry taken directly from OmniBonk's ScaffoldLobbyPanel.
        card=RectChild(safePanel.transform,"Panel");card.anchorMin=card.anchorMax=card.pivot=new Vector2(.5f,.5f);
        card.anchoredPosition=Vector2.zero;card.sizeDelta=new Vector2(500,785);
        card.gameObject.AddComponent<Image>().color=Ink("#0A0908");
        var fill=RectChild(card,"Fill");Stretch(fill);fill.offsetMin=new Vector2(3,3);fill.offsetMax=new Vector2(-3,-3);
        fill.gameObject.AddComponent<Image>().color=Ink("#1B1714",.98f);fill.GetComponent<Image>().raycastTarget=false;
        title=AddLabel(card,"Your Lobby",30,34);Top(title.rectTransform,0,-16,450,34);title.color=Ink("#F2DFA6");
        subtitle=AddLabel(card,"Direct IP",18,22);Top(subtitle.rectTransform,0,-54,450,22);subtitle.color=Ink("#A99C86");
        Rule(card,-82);

        form=RectChild(card,"Connection options").gameObject;Stretch((RectTransform)form.transform);
        var h=AddLabel(form.transform,"Host a lobby",24,36);Top(h.rectTransform,0,-103,450,36);h.color=Ink("#F2DFA6");
        hostPort=MakeInput(form.transform,"UDP port","27015",5);Top((RectTransform)hostPort.transform,0,-147,430,54);hostPort.contentType=TMP_InputField.ContentType.IntegerNumber;
        hostButton=MakeButton(form.transform,"Host",Host);PlaceButton(hostButton,0,-215);
        Rule(form.transform,-282);
        var j=AddLabel(form.transform,"Join a lobby",24,36);Top(j.rectTransform,0,-300,450,36);j.color=Ink("#F2DFA6");
        joinAddress=MakeInput(form.transform,"Host IP:port","",64);Top((RectTransform)joinAddress.transform,0,-343,430,54);
        joinSecret=MakeInput(form.transform,"Private invite","",64);Top((RectTransform)joinSecret.transform,0,-408,430,54);joinSecret.contentType=TMP_InputField.ContentType.Password;
        joinButton=MakeButton(form.transform,"Join",Join);PlaceButton(joinButton,0,-478);

        waiting=RectChild(card,"Members").gameObject;Stretch((RectTransform)waiting.transform);
        var well=RectChild(waiting.transform,"Member well");Top(well,0,-110,446,195);well.gameObject.AddComponent<Image>().color=Ink("#0E0C0A",.55f);
        inviteText=AddLabel(well,"",25,180);Top(inviteText.rectTransform,0,-8,422,178);inviteText.enableWordWrapping=true;
        copyButton=MakeButton(waiting.transform,"Copy private invite",CopyInvite);PlaceButton(copyButton,0,-365);
        waiting.SetActive(false);
        Rule(card,-545);
        status=AddLabel(card,"",20,74);Top(status.rectTransform,0,-555,430,74);status.color=Ink("#E8B94F");status.enableWordWrapping=true;
        backButton=MakeButton(card,"Back",Back);PlaceButton(backButton,-115,-671);
        safeButton=MakeButton(form.transform,"SafeMenu",ShowSafeSettings);PlaceButton(safeButton,115,-671);
        BuildSafeSettings();

        // Same native window registry as the PC lobby: controller focus can't get stuck on PLAY.
        lobbyWindow=safePanel.AddComponent<Window>();lobbyWindow.startBtn=hostButton.GetComponentInParent<MyButton>();
        Link(hostPort,null,hostButton);Link(hostButton,hostPort,joinAddress);Link(joinAddress,hostButton,joinSecret);
        Link(joinSecret,joinAddress,joinButton);Link(joinButton,joinSecret,safeButton);Link(safeButton,joinButton,backButton);Link(backButton,safeButton,null);
        Link(copyButton,null,backButton);
        Canvas.ForceUpdateCanvases();FitCard(safe);
        WindowManager.activeWindow?.FindAllButtonsInWindow();
    }
    private Button copyButton;

    private void Update()
    {
        if (canvasObject == null || menu == null) return;
        var safe = (RectTransform)canvasObject.transform.GetChild(0);
        if (lastSafe != Screen.safeArea || lastWidth != Screen.width || lastHeight != Screen.height) { RefreshSafeArea(safe); Canvas.ForceUpdateCanvases(); FitCard(safe); }
        bool atMain = SaveManager.loaded && SaveManager.Instance?.config?.otherSettings != null && SaveManager.Instance.config.otherSettings.hasAcceptedPhotoSensitivity && menu.tabMenu != null && menu.tabMenu.activeInHierarchy &&
            (menu.settings == null || !menu.settings.activeInHierarchy) && (menu.credits == null || !menu.credits.activeInHierarchy) &&
            (menu.GetComponent<AndroidModsMenu>()?.IsOpen != true);
        if (shown && (!atMain || (safePanel!=null&&!safePanel.activeSelf))) { CancelAndHide(); return; }
        openerRoot.SetActive(atMain&&!shown);
        if (!shown) return;
        if (MyInputManager.GetButtonDown(MyInputManager.UIAbort) && (joinAddress == null || !joinAddress.isFocused) && (joinSecret == null || !joinSecret.isFocused) && (hostPort == null || !hostPort.isFocused)) { Back(); return; }
        if (session == null) return;
        session.Poll();
        if ((!localHost && session.Connected) || (localHost && session.ConnectedPeers.Count > 0))
        {
            // Stop permitting new peers before the two-device native lobby starts.
            session.AcceptingPlayers=false;
            var candidate=session;
            // Detach ownership before a synchronous scene change can invoke OnDestroy.
            session=null;
            try
            {
                if (enterGameLobby(candidate)) { if(this!=null&&safePanel!=null) Hide(); return; }
                if(this==null){candidate.Dispose();return;}
                session=candidate; candidate.AcceptingPlayers=true; SetStatus("Game lobby is not ready yet.");
            }
            catch (Exception ex) { candidate.Dispose(); if(this!=null){SetStatus("Game lobby could not start: "+ex.GetType().Name);ShowForm();} }
        }
        else if (!localHost && Time.unscaledTime > joinDeadline){CancelSession();ShowForm();SetStatus("Connection timed out. Check IP, UDP forwarding and invite.");}
    }

    private void Show()
    {
        shown=true;HideChrome();openerRoot.SetActive(false);ShowForm();SetStatus("");
        safePanel.SetActive(true);Canvas.ForceUpdateCanvases();FitCard((RectTransform)canvasObject.transform.GetChild(0));lobbyWindow?.FindAllButtonsInWindow();
        EventSystem.current?.SetSelectedGameObject(hostButton.gameObject);
    }
    private void Hide()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=false;
        shown=false;if(safePanel!=null)safePanel.SetActive(false);RestoreChrome();
        invite=null;if(inviteText!=null)inviteText.text="";if(joinSecret!=null)joinSecret.text="";
        if(opener!=null&&menu!=null&&menu.tabMenu!=null&&menu.tabMenu.activeInHierarchy)
        { openerRoot.SetActive(true);EventSystem.current?.SetSelectedGameObject(opener.gameObject); }
    }
    private void HideChrome()
    {
        foreach(var root in new[]{menu.tabMenu,menu.leaderboards,menu.quickQuests})
        {
            if(root==null||!root.activeSelf)continue;
            var group=root.GetComponent<CanvasGroup>()??root.AddComponent<CanvasGroup>();
            hidden.Add((group,group.alpha,group.interactable,group.blocksRaycasts));
            group.alpha=0;group.interactable=false;group.blocksRaycasts=false;
        }
    }
    private void RestoreChrome()
    {
        foreach(var x in hidden)if(x.group!=null)
        {x.group.alpha=x.alpha;x.group.interactable=x.interactable;x.group.blocksRaycasts=x.raycasts;}
        hidden.Clear();
    }
    private void CancelAndHide(){CancelSession();Hide();}
    private void CancelSession(){var current=session;session=null;if(current!=null)current.Dispose();invite=null;}
    private void ShowForm()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=false;safeSettings.SetActive(false);status.gameObject.SetActive(true);
        title.text="Your Lobby";subtitle.text="Direct IP";
        waiting.SetActive(false);form.SetActive(true);
        PlaceButton(backButton,-115,-671);
        if(lobbyWindow!=null){lobbyWindow.startBtn=hostButton.GetComponentInParent<MyButton>();lobbyWindow.FindAllButtonsInWindow();}
        Link(backButton,safeButton,null);
        var nav=backButton.navigation;nav.selectOnRight=safeButton;backButton.navigation=nav;
        nav=safeButton.navigation;nav.selectOnLeft=backButton;safeButton.navigation=nav;
    }
    private void ShowWaiting(bool host){form.SetActive(false);safeSettings.SetActive(false);PlaceButton(backButton,0,-671);waiting.SetActive(true);copyButton.GetComponentInParent<MyButton>().gameObject.SetActive(host);inviteText.text=host?"Waiting for your friend.\\nShare your reachable IP:port and private invite.":"Connecting…";Link(backButton,host?copyButton:null,null);if(lobbyWindow!=null){lobbyWindow.startBtn=(host?copyButton:backButton).GetComponentInParent<MyButton>();lobbyWindow.FindAllButtonsInWindow();}EventSystem.current?.SetSelectedGameObject((host?copyButton:backButton).gameObject);}
    private void Back()
    {
        if(showingSettings){ShowForm();EventSystem.current?.SetSelectedGameObject(safeButton.gameObject);}
        else CancelAndHide();
    }

    private void BuildSafeSettings()
    {
        safeSettings=RectChild(card,"OmniSafeMenu settings").gameObject;
        Stretch((RectTransform)safeSettings.transform);
        var root=safeSettings.transform;
        var hint=AddLabel(root,"Multiplayer only / Solo unchanged",18,26);
        Top(hint.rectTransform,0,-95,450,26);hint.color=Ink("#A99C86");
        enabledButton=MakeButton(root,"SafeMenu: ON",()=>{OmniSafeAndroidSettings.Enabled=!OmniSafeAndroidSettings.Enabled;RefreshSafeSettings();});
        PlaceButton(enabledButton,0,-127);
        effectsButton=MakeButton(root,"Hide reward FX: ON",()=>{OmniSafeAndroidSettings.HideEffects=!OmniSafeAndroidSettings.HideEffects;RefreshSafeSettings();});
        PlaceButton(effectsButton,0,-190);
        groupButton=MakeButton(root,"Layout: Rewards",()=>{editChest=!editChest;RefreshSafeSettings();});
        PlaceButton(groupButton,0,-253);
        xValue=AddLabel(root,"X",20,26);Top(xValue.rectTransform,0,-320,430,26);
        xSlider=MakeSlider(root,-349,-.25f,.25f,0,v=>ChangeLayout(0,v));
        yValue=AddLabel(root,"Y",20,26);Top(yValue.rectTransform,0,-390,430,26);
        ySlider=MakeSlider(root,-419,-.25f,.25f,0,v=>ChangeLayout(1,v));
        scaleValue=AddLabel(root,"Scale",20,26);Top(scaleValue.rectTransform,0,-460,430,26);
        scaleSlider=MakeSlider(root,-489,.5f,1f,1,v=>ChangeLayout(2,v));
        resetButton=MakeButton(root,"Reset layout",()=>{OmniSafeAndroidSettings.SetLayout(editChest,new Vector3(0,0,1));RefreshSafeSettings();});
        PlaceButton(resetButton,0,-565);
        Link(enabledButton,null,effectsButton);Link(effectsButton,enabledButton,groupButton);
        Link(groupButton,effectsButton,xSlider);Link(xSlider,groupButton,ySlider);Link(ySlider,xSlider,scaleSlider);
        Link(scaleSlider,ySlider,resetButton);Link(resetButton,scaleSlider,backButton);
        safeSettings.SetActive(false);
    }

    private void ShowSafeSettings()
    {
        if(session!=null)return;
        showingSettings=true;form.SetActive(false);waiting.SetActive(false);status.gameObject.SetActive(false);
        title.text="OmniSafeMenu";subtitle.text="Touch and popup layout";
        safeSettings.SetActive(true);PlaceButton(backButton,0,-671);
        Link(backButton,resetButton,null);
        RefreshSafeSettings();
        if(lobbyWindow!=null){lobbyWindow.startBtn=enabledButton.GetComponentInParent<MyButton>();lobbyWindow.FindAllButtonsInWindow();}
        EventSystem.current?.SetSelectedGameObject(enabledButton.gameObject);
    }

    private void SetButtonLabel(Button button,string value)
    {
        var native=button.GetComponentInParent<MyButton>();
        var wrapper=native!=null?native.GetComponent<ButtonTextWrapper>():null;
        var label=wrapper!=null?wrapper.t_text:button.GetComponentInChildren<TextMeshProUGUI>(true);
        if(label==null)return;
        label.text=value;label.fontSize=26;
        if(wrapper!=null)
        {
            label.rectTransform.sizeDelta=new Vector2(Mathf.Min(390,Mathf.Max(1,label.GetPreferredValues(value).x)),40);
            label.ForceMeshUpdate(false,false);wrapper.Refresh();
        }
    }

    private void RefreshSafeSettings()
    {
        SetButtonLabel(enabledButton,"SafeMenu: "+(OmniSafeAndroidSettings.Enabled?"ON":"OFF"));
        SetButtonLabel(effectsButton,"Hide reward FX: "+(OmniSafeAndroidSettings.HideEffects?"ON":"OFF"));
        SetButtonLabel(groupButton,"Layout: "+(editChest?"Chests":"Rewards"));
        var value=OmniSafeAndroidSettings.Layout(editChest);
        xSlider.SetValueWithoutNotify(value.x);ySlider.SetValueWithoutNotify(value.y);scaleSlider.SetValueWithoutNotify(value.z);
        RefreshLayoutLabels(value);
    }

    private void RefreshLayoutLabels(Vector3 value)
    {
        xValue.text="Horizontal offset: "+Mathf.RoundToInt(value.x*100)+"%";
        yValue.text="Vertical offset: "+Mathf.RoundToInt(value.y*100)+"%";
        scaleValue.text="Popup scale: "+Mathf.RoundToInt(value.z*100)+"%";
    }

    private void ChangeLayout(int axis,float value)
    {
        var layout=OmniSafeAndroidSettings.Layout(editChest);
        if(axis==0)layout.x=value;else if(axis==1)layout.y=value;else layout.z=value;
        OmniSafeAndroidSettings.SetLayout(editChest,layout);
        RefreshLayoutLabels(OmniSafeAndroidSettings.Layout(editChest));
    }

    private static Slider MakeSlider(Transform parent,float y,float min,float max,float initial,UnityEngine.Events.UnityAction<float> onChange)
    {
        var rect=RectChild(parent,"Layout slider");Top(rect,0,y,390,36);
        var bg=RectChild(rect,"Track");Stretch(bg);bg.offsetMin=new Vector2(0,10);bg.offsetMax=new Vector2(0,-10);
        bg.gameObject.AddComponent<Image>().color=Ink("#2E2721");
        var fillArea=RectChild(rect,"Fill area");Stretch(fillArea);fillArea.offsetMin=new Vector2(18,10);fillArea.offsetMax=new Vector2(-18,-10);
        var fill=RectChild(fillArea,"Fill");Stretch(fill);var fi=fill.gameObject.AddComponent<Image>();fi.color=Ink("#A99C86");fi.raycastTarget=false;
        var handleArea=RectChild(rect,"Handle area");Stretch(handleArea);handleArea.offsetMin=new Vector2(18,0);handleArea.offsetMax=new Vector2(-18,0);
        var handle=RectChild(handleArea,"Handle");handle.anchorMin=new Vector2(0,0);handle.anchorMax=new Vector2(0,1);handle.sizeDelta=new Vector2(36,0);
        var image=handle.gameObject.AddComponent<Image>();image.color=Ink("#F2DFA6");
        var slider=rect.gameObject.AddComponent<Slider>();slider.targetGraphic=image;slider.fillRect=fill;slider.handleRect=handle;
        slider.minValue=min;slider.maxValue=max;slider.value=initial;slider.onValueChanged.AddListener(onChange);return slider;
    }

    private void SetStatus(string value){if(status!=null)status.text=value;}

    private void Host()
    {
        if (session!=null)return;
        if (!int.TryParse(hostPort.text,out int port)||port<1||port>65535){SetStatus("Enter a valid UDP port.");return;}
        try
        {
            invite=DirectSession.CreateInviteSecret();session=new DirectSession(true,invite,playerName());session.MaxGuests=1;localHost=true;
            session.Failure+=OnFailure;session.StartHost(port,sharedExperience==null||sharedExperience());ShowWaiting(true);
            SetStatus("Hosting on UDP "+session.LocalPort+". Waiting for your friend.");
        }
        catch(Exception ex){CancelSession();ShowForm();SetStatus("Could not host: "+ex.GetType().Name);}
    }
    private void Join()
    {
        if(session!=null)return;
        if(!TryEndpoint(joinAddress.text,out var ip,out int port)){SetStatus("Enter the host's IPv4:port, for example 192.168.1.50:27015.");return;}
        try
        {
            session=new DirectSession(false,joinSecret.text.Trim(),playerName());localHost=false;session.Failure+=OnFailure;
            joinDeadline=Time.unscaledTime+20;session.Join(ip,port);ShowWaiting(false);SetStatus("Connecting to host…");
        }
        catch(Exception ex){CancelSession();ShowForm();SetStatus("Could not join: "+ex.GetType().Name);}
    }
    private void OnFailure(string reason){if(shown)SetStatus(reason);}
    private void CopyInvite(){if(!string.IsNullOrEmpty(invite)){GUIUtility.systemCopyBuffer=invite;SetStatus("Private invite copied. Send it only to your friend.");}}
    private static bool TryEndpoint(string value,out string address,out int port)
    {
        address="";port=0;string[] split=(value??"").Trim().Split(':');
        if(split.Length!=2||!IPAddress.TryParse(split[0],out var ip)||ip.AddressFamily!=AddressFamily.InterNetwork||ip.Equals(IPAddress.Any)||ip.Equals(IPAddress.Broadcast)||!int.TryParse(split[1],out port)||port<1||port>65535)return false;
        address=ip.ToString();return true;
    }
    private void OnDestroy(){if(showingSettings)OmniSafeAndroidSettings.Save();CancelSession();RestoreChrome();if(playButton!=null)playButton.navigation=savedPlayNavigation;if(openerRoot!=null)Destroy(openerRoot);if(canvasObject!=null)Destroy(canvasObject);}

    private void RefreshSafeArea(RectTransform safe)
    {
        lastSafe=Screen.safeArea;lastWidth=Screen.width;lastHeight=Screen.height;
        var area=lastSafe.width>0&&lastSafe.height>0?lastSafe:new Rect(0,0,lastWidth,lastHeight);
        safe.anchorMin=new Vector2(area.xMin/Mathf.Max(1,lastWidth),area.yMin/Mathf.Max(1,lastHeight));safe.anchorMax=new Vector2(area.xMax/Mathf.Max(1,lastWidth),area.yMax/Mathf.Max(1,lastHeight));safe.offsetMin=safe.offsetMax=Vector2.zero;
    }
    private static RectTransform RectChild(Transform parent,string name){var rect=new GameObject(name,typeof(RectTransform)).GetComponent<RectTransform>();rect.SetParent(parent,false);return rect;}
    private static void Stretch(RectTransform rect){rect.anchorMin=Vector2.zero;rect.anchorMax=Vector2.one;rect.offsetMin=rect.offsetMax=Vector2.zero;}
    private static Color Ink(string hex,float alpha=1f){ColorUtility.TryParseHtmlString(hex,out var c);c.a=alpha;return c;}
    private static void Top(RectTransform rect,float x,float y,float width,float height)
    {rect.anchorMin=rect.anchorMax=rect.pivot=new Vector2(.5f,1f);rect.anchoredPosition=new Vector2(x,y);rect.sizeDelta=new Vector2(width,height);}
    private static void Rule(Transform parent,float y)
    {var r=RectChild(parent,"Rule");Top(r,0,y,430,2);var img=r.gameObject.AddComponent<Image>();img.color=Ink("#5A4A34",.85f);img.raycastTarget=false;}
    private void FitCard(RectTransform safe)
    {
        if(card==null)return;
        float factor=Mathf.Min(1f,Mathf.Min(safe.rect.width/510f,safe.rect.height/795f));
        if(factor>0f)card.localScale=Vector3.one*factor;
    }
    private static void Link(Selectable button,Selectable up,Selectable down)
    {if(button==null)return;var n=button.navigation;n.mode=Navigation.Mode.Explicit;n.selectOnUp=up;n.selectOnDown=down;n.selectOnLeft=n.selectOnRight=null;button.navigation=n;}
    private TextMeshProUGUI AddLabel(Transform parent,string text,float size,float height)
    {
        var rect=RectChild(parent,"Label");rect.sizeDelta=new Vector2(430,height);
        var label=rect.gameObject.AddComponent<TextMeshProUGUI>();
        var source=menu.btnPlay.GetComponentInChildren<TextMeshProUGUI>(true);
        if(source!=null){label.font=source.font;label.fontSharedMaterial=source.fontSharedMaterial;}else label.font=TMP_Settings.defaultFontAsset;
        label.text=text;label.fontSize=size;label.alignment=TextAlignmentOptions.Center;label.color=Ink("#F2DFA6");label.raycastTarget=false;return label;
    }
    private Button MakeButton(Transform parent,string text,UnityEngine.Events.UnityAction click)=>ClonePlayButton(parent,text,click,true);
    private Button ClonePlayButton(Transform parent,string text,UnityEngine.Events.UnityAction click,bool compact)
    {
        // Original game button visuals, sprite, wrapper, hover, selection and layout.
        var go=Instantiate(menu.btnPlay.gameObject,parent,false);go.name="OmniBonk "+text;
        foreach(var loc in go.GetComponentsInChildren<LocalizeStringEvent>(true))DestroyImmediate(loc);
        var original=go.GetComponent<MyButtonNormal>();var b=original!=null?original.GetButton():go.GetComponentInChildren<Button>(true);
        if(b==null||original==null){Destroy(go);return null;}
        // Same field transfer as upstream ButtonStyle.CaptureAndRemove; concrete
        // native subclass avoids inheriting any PLAY action or adding listeners twice.
        var bg=original.background;var normal=original.defaultColor;var hover=original.hoverColor;
        var scale=original.scaleOnHover;var hoverScale=original.hoverScale;
        var overlay=original.disabledOverlay;var sfx=original.customSfx;
        b.onClick=new Button.ButtonClickedEvent();
        DestroyImmediate(original);
        var native=go.AddComponent<OmniBonkNativeLobbyButton>();
        native.background=bg!=null?bg:b.targetGraphic as MaskableGraphic;
        native.defaultColor=normal;native.hoverColor=hover;native.scaleOnHover=scale;
        native.hoverScale=hoverScale;native.disabledOverlay=overlay;native.customSfx=sfx;
        native.Bind(b,click);
        var wrapper=go.GetComponent<ButtonTextWrapper>();
        var label=wrapper!=null?wrapper.t_text:go.GetComponentInChildren<TextMeshProUGUI>(true);
        if(label!=null)
        {
            label.text=text;
            if(wrapper!=null)
            {
                if(compact){label.fontSize=30;wrapper.paddingY=6;}
                var size=label.GetPreferredValues(text);label.rectTransform.sizeDelta=new Vector2(Mathf.Min(390,Mathf.Max(1,size.x)),compact?40:label.rectTransform.sizeDelta.y);
                label.ForceMeshUpdate(false,false);wrapper.Refresh();
            }
        }
        if(compact)go.transform.localScale=Vector3.one;
        go.SetActive(true);
        return b;
    }
    private static void PlaceButton(Button b,float x,float y)
    {
        // The clone may contain its Button on a child. Position the wrapper root.
        var native=b.GetComponentInParent<MyButton>();var rect=(RectTransform)(native!=null?native.transform:b.transform);
        var size=rect.sizeDelta;Top(rect,x,y,Mathf.Min(430,Mathf.Max(80,size.x)),Mathf.Max(52,size.y));
    }
    private TMP_InputField MakeInput(Transform parent,string hint,string value,int limit)
    {
        var rect=RectChild(parent,hint);var bg=rect.gameObject.AddComponent<Image>();bg.color=Ink("#2E2721",.97f);
        var area=RectChild(rect,"Text area");Stretch(area);area.offsetMin=new Vector2(12,5);area.offsetMax=new Vector2(-12,-5);area.gameObject.AddComponent<RectMask2D>();
        var placeholder=AddLabel(area,hint,23,1);Stretch(placeholder.rectTransform);placeholder.alignment=TextAlignmentOptions.MidlineLeft;placeholder.color=Ink("#A99C86");placeholder.enableWordWrapping=false;
        var label=AddLabel(area,"",23,1);Stretch(label.rectTransform);label.alignment=TextAlignmentOptions.MidlineLeft;label.enableWordWrapping=false;
        var field=rect.gameObject.AddComponent<TMP_InputField>();field.targetGraphic=bg;field.textViewport=area;field.textComponent=label;field.placeholder=placeholder;field.lineType=TMP_InputField.LineType.SingleLine;field.characterLimit=limit;field.text=value;return field;
    }

}

// Native Unity's MyButton.Awake only registers the two click delegates. Bind
// explicitly after cloning so inactive and active objects behave identically.
internal sealed class OmniBonkNativeLobbyButton : MyButtonNormal
{
    private UnityEngine.Events.UnityAction action;
    protected new void Awake() { }
    internal void Bind(Button target, UnityEngine.Events.UnityAction click)
    {
        button=target;action=click;
        button.onClick=new Button.ButtonClickedEvent();
        button.onClick.AddListener(OnClick);button.onClick.AddListener(PlaySfx);
    }
    protected override void OnClick()=>action?.Invoke();
    public override void StartHover(){if(background!=null)base.StartHover();}
    public override void StopHover(){if(background!=null)base.StopHover();}
}
#endif
