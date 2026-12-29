#if (UNITY_ANDROID && !UNITY_EDITOR) || OMNIBONK_COMPILE_DIAGNOSTICS
using System;
using System.Net;
using System.Collections.Generic;
using UnityEngine.Localization.Components;
using System.Net.Sockets;
using System.Net.NetworkInformation;
using OmniBonk.Direct;
using OmniBonk.Configuration;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using UnityEngine.Networking;

// Mobile-landscape adaptation of OmniBonk's native button style and lobby scaffold.
// Original UI reference: CEOYap/omnibonk 605a788ba27ab3d2895998182d72c0a5f9ab924a,
// src/plugin/Patches/MainMenu.cs, src/plugin/Helpers/ButtonStyle.cs and unity-ui/Assets/Editor/ScaffoldLobbyPanel.cs.
// The original networking adapter and lobby handoff remain unchanged.
internal sealed class OmniBonkAndroidLobby : MonoBehaviour
{
    // Reference-space geometry, scaled to the display safe rectangle. 88-unit native
    // button targets and a spacious two-column card replace the narrow PC-sized menu.
    private const float CardWidth=1200, CardHeight=940, ButtonHeight=88, SideX=285;
    private static Func<DirectSession,bool> enterGameLobby;
    private static Func<string> playerName;
    private static Func<bool> sharedExperience;
    private const string SecretKey="OmniBonk.Android.HostSecret.v2", HostAddressKey="OmniBonk.Android.HostAddress.v2", HostPortKey="OmniBonk.Android.HostPort.v2", GuestCodeKey="OmniBonk.Android.GuestInvite.v2";
    // In-memory room intent survives Unity scene changes, not a process restart.
    // The original native game state and transport are still fully reset each run.
    private sealed class RoomPlan
    {
        internal readonly bool Host;
        internal readonly string Address, Secret;
        internal readonly int Port;
        internal readonly string LanPeer;
        internal RoomPlan(bool host,string address,int port,string secret,string lanPeer=null){LanPeer=lanPeer;Host=host;Address=address;Port=port;Secret=secret;}
    }
    private static RoomPlan lastRoom;
    private static bool returnToRoom;
    internal static void RequestRematch(){if(lastRoom!=null)returnToRoom=true;}
    internal static void ForgetRoom(){lastRoom=null;returnToRoom=false;}
    private RoomPlan currentRoom;
    private bool reconnecting;
    private float retryUntil,retryAt;
    private bool haveRoster,lastConnected,lastReady,lastStarted,lastStarting,lastHost;
    private IReadOnlyList<DirectLobbyMember> lastMembers;
    private Image backdrop;
    private RectTransform safeArea;
    private MainMenu menu;
    private DirectSession session;
    private GameObject canvasObject, safePanel, form, joinPanel, waiting, openerRoot, optionsPanel, addressOverridePanel;
    private RectTransform waitingColumn;
    private GameObject sharingPanel;
    private TextMeshProUGUI guestConnectionHint;
    private GameObject footerRule;
    private Button opener, playButton, hostButton, openJoinButton, joinButton, backButton, pasteButton;
    private Button copyLanButton, startButton, optionsButton, leaveLobbyButton, optionsBackButton, publicOverrideButton, applyOverrideButton;
    private Button landingOptionsButton;
    private readonly Button[] optionButtons=new Button[8];
    private Navigation savedPlayNavigation;
    private RectTransform card;
    private Window lobbyWindow;
    private readonly List<(CanvasGroup group,float alpha,bool interactable,bool raycasts)> hidden = new List<(CanvasGroup,float,bool,bool)>();
    private TMP_InputField hostAddress, hostPort, joinSecret;
    private Button readyButton, renewButton;
    private TextMeshProUGUI status, lanAddressText, wanAddressText;
    private readonly TextMeshProUGUI[] memberNames=new TextMeshProUGUI[DirectSession.MaxPlayers];
    private readonly TextMeshProUGUI[] memberReadiness=new TextMeshProUGUI[DirectSession.MaxPlayers];
    private bool lastHostReady, showingJoin, showingOptions, showingOverride;
    private string invite;
    private bool shown;
    private float joinDeadline;
    private bool localHost;
    private string hostLanAddress="",hostPublicAddress="";
    private UnityWebRequest publicLookup;
    private bool publicAddressLookupFailed;
    private bool joinAbort;
    private Rect lastSafe;
    private GameObject safeSettings;
    private TextMeshProUGUI title, subtitle, xValue, yValue, scaleValue, chestYValue;
    private Button safeButton, enabledButton, soloProtectionButton, soloLayoutButton, soloNonBlockingButton, effectsButton, resetButton;
    private Slider xSlider, ySlider, scaleSlider, chestYSlider;
    private bool showingSettings;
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
        Debug.Log("[OmniBonk OB36] MainMenu lobby component started");
        menu = GetComponent<MainMenu>();
        if (menu == null || menu.btnPlay == null || enterGameLobby == null) { enabled = false; return; }
        // Match OmniBonk's native MainMenu clone, not a floating screen-space button.
        var play = menu.btnPlay.transform;
        var column = play.parent;
        opener = ClonePlayButton(column, "OmniBonk", Show, false);
        if (opener == null) { enabled = false; return; }
        openerRoot=opener.GetComponentInParent<OmniBonkNativeLobbyButton>(true).gameObject;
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
        // Only interactive content is inset. The backdrop fills the whole immersive
        // display, including the screen area next to a camera cutoff/notch.
        var backdropRect=RectChild(canvasObject.transform,"Fullscreen backdrop");Stretch(backdropRect);
        backdrop=backdropRect.gameObject.AddComponent<Image>();backdrop.color=new Color(0f,0f,0f,0.78f);backdrop.enabled=false;
        var safe=RectChild(canvasObject.transform,"Display safe area");safeArea=safe;RefreshSafeArea(safe);
        safePanel=RectChild(safe,"MTLobbyPanel").gameObject;Stretch((RectTransform)safePanel.transform);
        safePanel.SetActive(false);

        // Original ScaffoldLobbyPanel palette and native UI widgets; wider geometry is mobile-specific.
        card=RectChild(safePanel.transform,"Panel");card.anchorMin=card.anchorMax=card.pivot=new Vector2(.5f,.5f);
        card.anchoredPosition=Vector2.zero;card.sizeDelta=new Vector2(CardWidth,CardHeight);
        card.gameObject.AddComponent<Image>().color=Ink("#0A0908");
        var fill=RectChild(card,"Fill");Stretch(fill);fill.offsetMin=new Vector2(3,3);fill.offsetMax=new Vector2(-3,-3);
        fill.gameObject.AddComponent<Image>().color=Ink("#1B1714",.98f);fill.GetComponent<Image>().raycastTarget=false;
        title=AddLabel(card,"Your Lobby",44,50);Top(title.rectTransform,0,-24,1080,50);title.color=Ink("#F2DFA6");
        subtitle=AddLabel(card,"Multiplayer",26,35);Top(subtitle.rectTransform,0,-79,1080,35);subtitle.color=Ink("#A99C86");
        Rule(card,-126);

        // A familiar native button grid, with room between controls for fingers.
        form=RectChild(card,"Main actions").gameObject;Stretch((RectTransform)form.transform);
        var connectHeader=AddLabel(form.transform,"Play together",28,45);Top(connectHeader.rectTransform,-SideX,-185,500,45);
        var settingsHeader=AddLabel(form.transform,"Preferences",28,45);Top(settingsHeader.rectTransform,SideX,-185,500,45);
        hostButton=MakeButton(form.transform,"Host",Host);PlaceButton(hostButton,-SideX,-264);
        openJoinButton=MakeButton(form.transform,"Join",ShowJoinForm);PlaceButton(openJoinButton,-SideX,-394);
        landingOptionsButton=MakeButton(form.transform,"Options",ShowNetplayOptions);PlaceButton(landingOptionsButton,SideX,-264);
        safeButton=MakeButton(form.transform,"SafeMenu",ShowSafeSettings);PlaceButton(safeButton,SideX,-394);
        var portHint=AddLabel(form.transform,"Host UDP port",26,38);Top(portHint.rectTransform,-SideX,-535,500,38);portHint.color=Ink("#A99C86");
        hostPort=MakeInput(form.transform,"UDP port",PlayerPrefs.GetString(HostPortKey,"27015"),5);
        hostPort.contentType=TMP_InputField.ContentType.IntegerNumber;Top((RectTransform)hostPort.transform,-SideX,-585,290,80);

        joinPanel=RectChild(card,"Join code").gameObject;Stretch((RectTransform)joinPanel.transform);
        var joinHint=AddLabel(joinPanel.transform,"Paste the invitation from the host",32,60);Top(joinHint.rectTransform,0,-220,1030,60);joinHint.enableWordWrapping=true;
        joinSecret=MakeInput(joinPanel.transform,"Invitation code",SavedInvitation(),64);
        Top((RectTransform)joinSecret.transform,0,-310,1000,96);joinSecret.contentType=TMP_InputField.ContentType.Standard;
        pasteButton=MakeButton(joinPanel.transform,"Paste & Join",PasteInvite);PlaceButton(pasteButton,-SideX,-485);
        joinButton=MakeButton(joinPanel.transform,"Join",Join);PlaceButton(joinButton,SideX,-485);
        joinPanel.SetActive(false);

        // The original framed member well and names/READY columns remain, but the
        // roster/share section and run controls each get their own landscape column.
        waiting=RectChild(card,"Lobby").gameObject;Stretch((RectTransform)waiting.transform);
        var well=RectChild(waiting.transform,"Members");Top(well,-SideX,-158,520,302);well.gameObject.AddComponent<Image>().color=Ink("#0E0C0A",.55f);
        var members=well.gameObject.AddComponent<VerticalLayoutGroup>();members.padding=new RectOffset(10,10,10,10);members.spacing=6;members.childAlignment=TextAnchor.MiddleCenter;
        members.childControlWidth=members.childForceExpandWidth=true;members.childControlHeight=members.childForceExpandHeight=false;
        // Six stable member rows; host first, followed by authenticated roster entries.
        for(int i=0;i<DirectSession.MaxPlayers;i++)(memberNames[i],memberReadiness[i])=CreateMemberRow(well,"Member "+(i+1));
        guestConnectionHint=AddLabel(waiting.transform,"Ready up when you are ready to play.",28,100);Top(guestConnectionHint.rectTransform,-SideX,-505,490,100);guestConnectionHint.enableWordWrapping=true;guestConnectionHint.color=Ink("#A99C86");
        var shared=RectChild(waiting.transform,"Invitation codes");Top(shared,-SideX,-472,520,285);sharingPanel=shared.gameObject;
        lanAddressText=AddLabel(shared,"",26,30);Top(lanAddressText.rectTransform,0,0,510,30);lanAddressText.richText=false;
        copyLanButton=MakeButton(shared,"Copy LAN Code",CopyLanAddress);PlaceButton(copyLanButton,0,-40);
        wanAddressText=AddLabel(shared,"",26,30);Top(wanAddressText.rectTransform,0,-146,510,30);wanAddressText.richText=false;
        copyButton=MakeButton(shared,"Copy Internet Code",CopyInvite);PlaceButton(copyButton,0,-186);
        publicOverrideButton=MakeButton(shared,"Set Internet IP",ShowAddressOverride);PlaceButton(publicOverrideButton,0,-186);
        waitingColumn=CreateButtonColumn(waiting.transform,SideX,-158,585);
        readyButton=MakeButton(waitingColumn,"Ready",ReadyOrStart);
        startButton=MakeButton(waitingColumn,"Start",StartGame);
        optionsButton=MakeButton(waitingColumn,"Options",ShowNetplayOptions);
        leaveLobbyButton=MakeButton(waitingColumn,"Leave Lobby",Back);
        waiting.SetActive(false);

        footerRule=MakeRule(card,"FooterRule",-772);
        status=AddLabel(card,"",28,65);Top(status.rectTransform,0,-746,1080,65);status.color=Ink("#E8B94F");status.enableWordWrapping=true;status.enableAutoSizing=true;status.fontSizeMin=22;status.fontSizeMax=28;
        backButton=MakeButton(card,"Back",Back);PlaceButton(backButton,0,-824);
        BuildNetplayOptions();BuildAddressOverride();BuildSafeSettings();

        // Native window registry: the cloned MyButton components retain controller navigation.
        lobbyWindow=safePanel.AddComponent<Window>();lobbyWindow.startBtn=hostButton.GetComponentInParent<MyButton>(true);
        Link(hostButton,null,openJoinButton,null,landingOptionsButton);Link(openJoinButton,hostButton,hostPort,null,safeButton);
        Link(landingOptionsButton,null,safeButton,hostButton,null);Link(safeButton,landingOptionsButton,backButton,openJoinButton,null);Link(hostPort,openJoinButton,backButton);
        Link(joinSecret,null,pasteButton);Link(pasteButton,joinSecret,backButton,null,joinButton);Link(joinButton,joinSecret,backButton,pasteButton,null);
        RefreshWaitingNavigation();
        Canvas.ForceUpdateCanvases();FitCard(safe);
        WindowManager.activeWindow?.FindAllButtonsInWindow();
    }
    private bool internet;
    private void OpenLanHost(RoomPlan room)
    {
        hostLanAddress=FindLanAddress();
        Debug.Log(IsLanAddress(hostLanAddress)?"[OmniBonk OB36] LAN code available via game UDP listener":"[OmniBonk OB36] No Wi-Fi IPv4 available for LAN code");
    }

    private Button copyButton;

    private void Update()
    {
        if (canvasObject == null || menu == null) return;
        var safe = safeArea;
        if (lastSafe != Screen.safeArea || lastWidth != Screen.width || lastHeight != Screen.height) { RefreshSafeArea(safe); Canvas.ForceUpdateCanvases(); FitCard(safe); }
        bool atMain = SaveManager.loaded && SaveManager.Instance?.config?.otherSettings != null && SaveManager.Instance.config.otherSettings.hasAcceptedPhotoSensitivity && menu.tabMenu != null && menu.tabMenu.activeInHierarchy &&
            (menu.settings == null || !menu.settings.activeInHierarchy) && (menu.credits == null || !menu.credits.activeInHierarchy) &&
            (menu.GetComponent<AndroidModsMenu>()?.IsOpen != true);
        if (shown && (!atMain || (safePanel!=null&&!safePanel.activeSelf))) { CancelAndHide(); return; }
        if(openerRoot.activeSelf!=(atMain&&!shown))openerRoot.SetActive(atMain&&!shown);
        if (!shown && atMain && returnToRoom && lastRoom!=null)
        {
            var room=lastRoom;returnToRoom=false;Show();internet=room.LanPeer==null;
            if(room.Host)BeginRoom(room,false);else{reconnecting=true;retryUntil=Time.unscaledTime+180;BeginRoom(room,true);}
        }
        if (!shown) return;
        PollPublicLookup();
        if (MyInputManager.GetButtonDown(MyInputManager.UIAbort) && (hostAddress == null || !hostAddress.isFocused) && (joinSecret == null || !joinSecret.isFocused) && (hostPort == null || !hostPort.isFocused)) { Back(); return; }
        if (session == null)
        {
            if(reconnecting && currentRoom!=null && Time.unscaledTime>=retryAt)
            {
                if(Time.unscaledTime>=retryUntil){reconnecting=false;ShowForm();SetStatus("Host hasn't returned yet. Join again when ready.");}
                else BeginRoom(currentRoom,true);
            }
            return;
        }
        bool hadPeer=session.ConnectedPeers.Count!=0;
        session.Poll();
        if(showingOptions&&localHost&&hadPeer!=(session.ConnectedPeers.Count!=0))RefreshNetplayOptions();
        if(joinAbort&&!localHost&&!reconnecting){
            joinAbort=false;CancelSession();ShowJoinForm();
            SetStatus("Connection ended. Check that the host is waiting and retry the code.");return;
        }
        if(showingOptions&&!localHost&&lastDisplayedOptions!=session.LobbyOptionFlags)RefreshNetplayOptions();
        // Never attach a stale frozen roster if someone left after the start
        // commit but before the native game accepted ownership.
        if(session.LobbyStarted&&!session.CanEnterLobby)
        {
            var room=currentRoom;CancelSession();
            if(localHost){BeginRoom(room,false);SetStatus("Lobby changed during start. Ready up again.");}
            else {reconnecting=true;retryUntil=Time.unscaledTime+180;retryAt=Time.unscaledTime+1;SetStatus("Lobby changed during start. Rejoining…");}
            return;
        }
        RefreshMembers();
        if (session.CanEnterLobby)
        {
            // Stop permitting new peers before the committed native roster starts.
            session.AcceptingPlayers=false;
            var candidate=session;
            // Detach ownership before a synchronous scene change can invoke OnDestroy.
            session=null;
            try
            {
                lastRoom=currentRoom;returnToRoom=false;
                if (enterGameLobby(candidate)) { StopPublicLookup(); candidate.Failure-=OnFailure; Debug.Log("[OmniBonk OB36] native character selection"); reconnecting=false; if(this!=null&&safePanel!=null) Hide(); return; }
                if(this==null){candidate.Dispose();return;}
                session=candidate; SetStatus("Game lobby is not ready yet.");
            }
            catch (Exception ex) { candidate.Dispose(); ForgetRoom(); reconnecting=false; if(this!=null){ShowForm();SetStatus("Game lobby could not start: "+ex.GetType().Name);} }
        }
        else if (!localHost && !session.Connected && Time.unscaledTime > joinDeadline)
        {
            if(reconnecting && Time.unscaledTime<retryUntil){CancelSession();retryAt=Time.unscaledTime+2;SetStatus("Waiting for host to return to lobby…");}
            else {reconnecting=false;Debug.LogWarning("[OmniBonk OB36] Guest timed out before authenticated lobby");CancelSession();ShowJoinForm();SetStatus(internet?"Connection timed out. Check host and UDP forwarding.":"LAN timed out. All LAN players must be on the same Wi-Fi.");}
        }
    }

    private void Show()
    {
        Debug.Log("[OmniBonk OB36] lobby opened");
        shown=true;HideChrome();openerRoot.SetActive(false);ShowForm();SetStatus("");
        backdrop.enabled=true;safePanel.SetActive(true);AchievementPopup.SetOmniBonkForeground(true,true);Canvas.ForceUpdateCanvases();FitCard(safeArea);lobbyWindow?.FindAllButtonsInWindow();
        EventSystem.current?.SetSelectedGameObject(hostButton.gameObject);
    }
    private void Hide()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=false;
        shown=false;AchievementPopup.SetOmniBonkForeground(true,false);if(backdrop!=null)backdrop.enabled=false;if(safePanel!=null)safePanel.SetActive(false);RestoreChrome();
        invite=null;showingOptions=false;showingJoin=false;showingOverride=false;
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
    private void CancelAndHide(){reconnecting=false;CancelSession();currentRoom=null;ForgetRoom();Hide();}
    private void CancelSession(){StopPublicLookup();joinAbort=false;var current=session;session=null;if(current!=null)current.Dispose();invite=null;}
    private void ShowForm()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=showingJoin=showingOptions=showingOverride=false;
        safeSettings.SetActive(false);optionsPanel.SetActive(false);joinPanel.SetActive(false);addressOverridePanel.SetActive(false);waiting.SetActive(false);form.SetActive(true);
        title.text="OmniBonk";subtitle.text="Multiplayer";footerRule.SetActive(false);
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-712,1080,76);
        VisibleButton(backButton,true);SetButtonLabel(backButton,"Back");PlaceButton(backButton,0,-824);
        Link(backButton,hostPort,null);FocusButton(hostButton);
    }
    private static string SavedInvitation()
    {
        string saved=PlayerPrefs.GetString(GuestCodeKey,"").Trim();
        return DirectInvite.TryDecode(saved,out _,out _,out _)?saved:"";
    }
    private void ShowJoinForm()
    {
        showingJoin=true;form.SetActive(false);waiting.SetActive(false);optionsPanel.SetActive(false);joinPanel.SetActive(true);
        title.text="Join Lobby";subtitle.text="OmniBonk";footerRule.SetActive(false);
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-625,1080,92);
        VisibleButton(backButton,true);SetButtonLabel(backButton,"Back");PlaceButton(backButton,0,-824);
        Link(backButton,joinButton,null);SetStatus("");FocusButton(pasteButton);
    }
    private void ShowWaiting(bool host)
    {
        showingJoin=showingOptions=showingOverride=false;addressOverridePanel.SetActive(false);
        form.SetActive(false);joinPanel.SetActive(false);optionsPanel.SetActive(false);safeSettings.SetActive(false);
        VisibleButton(backButton,false);waiting.SetActive(true);footerRule.SetActive(true);
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-785,1080,87);
        title.text=host?"Your Lobby":"Lobby";subtitle.text="OmniBonk";
        haveRoster=false;RefreshMembers();FocusButton(host?readyButton:leaveLobbyButton);
    }
    private void FocusButton(Button button)
    {
        if(button==null||!button.gameObject.activeInHierarchy||!button.interactable)return;
        if(lobbyWindow!=null){lobbyWindow.startBtn=button.GetComponentInParent<MyButton>(true);lobbyWindow.FindAllButtonsInWindow();}
        EventSystem.current?.SetSelectedGameObject(button.gameObject);
    }
    private static void VisibleButton(Button button,bool value)
    {var root=button==null?null:button.GetComponentInParent<MyButton>(true);if(root!=null&&root.gameObject.activeSelf!=value)root.gameObject.SetActive(value);}
    private static void InteractableButton(Button button,bool value)
    {if(button==null)return;var native=button.GetComponentInParent<MyButton>(true);if(native!=null)native.SetInteractable(value);else button.interactable=value;}

    private void RefreshMembers()
    {
        if(waiting==null||!waiting.activeSelf)return;
        bool connected=session!=null&&session.Connected&&session.ConnectedPeers.Count>0;
        bool ready=connected&&session.GuestLobbyReady;
        bool hostReady=session!=null&&session.HostLobbyReady;
        bool starting=session!=null&&session.LobbyStarting;
        bool started=session!=null&&session.LobbyStarted;
        // DirectSession exposes the same immutable view until an authenticated roster
        // or ready-state change. Avoid reformatting names or touching TMP every frame.
        var members=session?.LobbyMembers;
        if(haveRoster&&ReferenceEquals(lastMembers,members)&&lastConnected==connected&&lastReady==ready&&lastStarted==started&&lastStarting==starting&&lastHost==localHost&&lastHostReady==hostReady)return;
        haveRoster=true;lastMembers=members;lastConnected=connected;lastReady=ready;lastStarted=started;lastStarting=starting;lastHost=localHost;lastHostReady=hostReady;
        int count=members==null?0:Mathf.Min(members.Count,DirectSession.MaxPlayers);
        for(int i=0;i<DirectSession.MaxPlayers;i++)
        {
            var nameLabel=memberNames[i];var readyLabel=memberReadiness[i];
            if(i<count)
            {
                var member=members[i];bool self=session!=null&&member.ConnectionId==session.LocalId;
                nameLabel.text=member.Name+(member.IsHost?" (host)":"")+(self?" (you)":"");
                nameLabel.color=self?new Color(1f,.95f,.6f):Color.white;
                readyLabel.text=member.Ready?"READY":"NOT READY";
                readyLabel.color=member.Ready?new Color(.55f,.95f,.55f):Ink("#A99C86");
            }
            else
            {
                nameLabel.text=!localHost&&!connected&&i==0?"Connecting to host…":"Open slot";
                nameLabel.color=Ink("#A99C86",.65f);readyLabel.text="";
            }
        }
        subtitle.text="Players "+count+" / "+DirectSession.MaxPlayers;
        RefreshHostAddresses();
        VisibleButton(readyButton,localHost||connected);VisibleButton(startButton,localHost);VisibleButton(optionsButton,true);VisibleButton(leaveLobbyButton,true);
        SetButtonLabel(readyButton,(localHost?hostReady:ready)?"Not Ready":"Ready");
        InteractableButton(readyButton,!started&&!starting&&(localHost||connected));
        InteractableButton(startButton,connected&&!started&&!starting&&ready&&hostReady);
        InteractableButton(optionsButton,!started&&!starting);
        RefreshWaitingNavigation();lobbyWindow?.FindAllButtonsInWindow();
        if(!localHost&&connected&&!started&&!starting&&EventSystem.current?.currentSelectedGameObject==leaveLobbyButton.gameObject)FocusButton(readyButton);
        if(starting||started)SetStatus("Starting game with the ready players…");
        else if(connected)SetStatus(localHost?(ready?(hostReady?"Everyone is ready.":"Ready up before starting."):"Waiting for all connected players to ready up."):(ready?"Ready. Waiting for the host.":"Ready up when you're ready."));
    }
    private void RefreshHostAddresses()
    {
        if(lanAddressText==null||wanAddressText==null)return;
        sharingPanel.SetActive(localHost);guestConnectionHint.gameObject.SetActive(!localHost);
        bool canCopyLan=localHost&&IsLanAddress(hostLanAddress);
        bool canCopyWan=localHost&&!string.IsNullOrEmpty(invite);
        VisibleButton(copyLanButton,localHost);VisibleButton(copyButton,localHost&&(canCopyWan||!publicAddressLookupFailed));
        VisibleButton(publicOverrideButton,localHost&&!canCopyWan&&publicAddressLookupFailed);
        if(localHost)
        {
            // Invitations contain the endpoint and secret. Never expose raw IPs in the lobby.
            lanAddressText.text=canCopyLan?"LAN code ready":"LAN code unavailable";
            wanAddressText.text=canCopyWan?"Internet code ready":publicAddressLookupFailed?"Internet code unavailable":"Preparing internet code…";
            InteractableButton(copyLanButton,canCopyLan);InteractableButton(copyButton,canCopyWan);
        }
        RefreshRenewButton();if(showingOptions)RefreshOptionsNavigation();RefreshWaitingNavigation();lobbyWindow?.FindAllButtonsInWindow();
    }
    private void ReadyOrStart()
    {
        if(session==null||session.LobbyStarting||session.LobbyStarted)return;
        if(localHost)session.SetHostLobbyReady(!session.HostLobbyReady);
        else session.SetGuestLobbyReady(!session.GuestLobbyReady);
        RefreshMembers();
    }
    private void StartGame()
    {
        if(session==null||!localHost||session.LobbyStarting||session.LobbyStarted||!session.HostLobbyReady)return;
        if(!session.TryStartLobby(ModConfig.EnabledSharedExperience.Value))SetStatus("All connected players must be ready first.");
        RefreshMembers();
    }
    private void Back()
    {
        if(showingOptions){CloseNetplayOptions();return;}
        if(showingOverride){CloseAddressOverride();return;}
        if(showingSettings||showingJoin||waiting.activeSelf){
            reconnecting=false;CancelSession();currentRoom=null;ForgetRoom();ShowForm();SetStatus("");return;
        }
        CancelAndHide();
    }
    private void BuildNetplayOptions()
    {
        optionsPanel=RectChild(card,"Netplay Options").gameObject;Stretch((RectTransform)optionsPanel.transform);
        var left=CreateButtonColumn(optionsPanel.transform,-SideX,-155,545);
        var right=CreateButtonColumn(optionsPanel.transform,SideX,-155,545);
        string[] labels={"Saves","Shared XP","No Proj. Cap","No Enemy Cap","Skip Chest Anim","Duo Shrines","Endless","Fleeing"};
        for(int i=0;i<labels.Length;i++)
        {
            int option=i;optionButtons[i]=MakeButton(i<4?left:right,labels[i]+": OFF",()=>ToggleNetplayOption(option));
        }
        optionsBackButton=MakeButton(optionsPanel.transform,"Back",CloseNetplayOptions);PlaceButton(optionsBackButton,0,-824);
        renewButton=MakeButton(optionsPanel.transform,"New Code",RenewInvite);PlaceButton(renewButton,SideX,-708);
        VisibleButton(renewButton,false);optionsPanel.SetActive(false);
    }
    private void RefreshRenewButton()
    {
        bool available=showingOptions&&localHost&&session!=null&&session.ConnectedPeers.Count==0&&currentRoom!=null;
        VisibleButton(renewButton,available);
    }
    private bool CanEditHostSettings=>session==null||localHost&&!session.LobbyStarting&&!session.LobbyStarted;
    private byte lastDisplayedOptions;
    private byte LocalOptionFlags()
    {
        byte flags=0;for(int i=1;i<=6;i++)if(ReadOption(i))flags|=(byte)(1<<(i-1));return flags;
    }
    private bool ReadOption(int i)
    {
        if(i==7)return ModConfig.NativeFleeing.Value;
        if(i>0&&session!=null&&!localHost)return (session.LobbyOptionFlags&(1<<(i-1)))!=0;
        switch(i)
        {
            case 0:return ModConfig.AllowSavesDuringNetplay.Value;
            case 1:return ModConfig.EnabledSharedExperience.Value;
            case 2:return ModConfig.NoProjectileCap.Value;
            case 3:return ModConfig.NoEnemyCap.Value;
            case 4:return ModConfig.SkipChestAnimation.Value;
            case 5:return ModConfig.ShrineDuoBoost.Value;
            case 6:return ModConfig.EndlessRun.Value;
            default:return false;
        }
    }
    private void ToggleNetplayOption(int i)
    {
        if(i!=0&&!CanEditHostSettings)return;
        if(i==7)
        {
            ModConfig.NativeFleeing.Value=!ModConfig.NativeFleeing.Value;
            ModConfig.Save();RefreshNetplayOptions();return;
        }
        bool value=!ReadOption(i);
        switch(i)
        {
            case 0:ModConfig.AllowSavesDuringNetplay.Value=value;break;
            case 1:ModConfig.EnabledSharedExperience.Value=value;break;
            case 2:ModConfig.NoProjectileCap.Value=value;break;
            case 3:ModConfig.NoEnemyCap.Value=value;break;
            case 4:ModConfig.SkipChestAnimation.Value=value;break;
            case 5:ModConfig.ShrineDuoBoost.Value=value;break;
            case 6:ModConfig.EndlessRun.Value=value;break;
        }
        ModConfig.Save();if(session!=null&&localHost)session.SetHostLobbyOptions(LocalOptionFlags());RefreshNetplayOptions();
    }
    private void RefreshNetplayOptions()
    {
        if(session!=null)lastDisplayedOptions=session.LobbyOptionFlags;
        string[] labels={"Saves","Shared XP","No Proj. Cap","No Enemy Cap","Skip Chest Anim","Duo Shrines","Endless","Fleeing"};
        for(int i=0;i<labels.Length;i++)
        {
            if(i==7)
            {
                VisibleButton(optionButtons[i],session==null||localHost);
                if(session!=null&&!localHost)continue;
            }
            bool editable=i==0||CanEditHostSettings;
            SetButtonLabel(optionButtons[i],labels[i]+": "+(ReadOption(i)?"ON":"OFF"));
            InteractableButton(optionButtons[i],editable);
        }
        RefreshRenewButton();RefreshOptionsNavigation();
        lobbyWindow?.FindAllButtonsInWindow();
    }
    private void ShowNetplayOptions()
    {
        if(session!=null&&(session.LobbyStarting||session.LobbyStarted))return;
        showingOptions=true;form.SetActive(false);joinPanel.SetActive(false);waiting.SetActive(false);footerRule.SetActive(false);VisibleButton(backButton,false);
        title.text="Netplay Options";subtitle.text=CanEditHostSettings?"":"The host controls game rules";
        status.gameObject.SetActive(false);optionsPanel.SetActive(true);
        RefreshNetplayOptions();FocusButton(optionButtons[0]);
    }
    private void CloseNetplayOptions()
    {
        showingOptions=false;optionsPanel.SetActive(false);
        if(session==null){ShowForm();return;}
        // Keep readiness, invite, and session ownership when returning from the options view.
        waiting.SetActive(true);footerRule.SetActive(true);status.gameObject.SetActive(true);Top(status.rectTransform,0,-785,1080,87);
        title.text=localHost?"Your Lobby":"Lobby";subtitle.text="OmniBonk";
        haveRoster=false;RefreshMembers();FocusButton(optionsButton);
    }
    private void BuildAddressOverride()
    {
        addressOverridePanel=RectChild(card,"Manual Internet Address").gameObject;Stretch((RectTransform)addressOverridePanel.transform);
        var note=AddLabel(addressOverridePanel.transform,"Automatic public IP detection failed. Enter your router's public IPv4 address.",30,104);
        Top(note.rectTransform,0,-205,1010,104);note.enableWordWrapping=true;
        hostAddress=MakeInput(addressOverridePanel.transform,"Public IPv4",PlayerPrefs.GetString(HostAddressKey,""),64);
        Top((RectTransform)hostAddress.transform,0,-338,830,96);
        applyOverrideButton=MakeButton(addressOverridePanel.transform,"Apply",ApplyPublicIpOverride);PlaceButton(applyOverrideButton,-SideX,-505);
        var cancel=MakeButton(addressOverridePanel.transform,"Back",CloseAddressOverride);PlaceButton(cancel,SideX,-505);
        Link(hostAddress,null,applyOverrideButton);Link(applyOverrideButton,hostAddress,null,null,cancel);Link(cancel,hostAddress,null,applyOverrideButton,null);
        addressOverridePanel.SetActive(false);
    }
    private void ShowAddressOverride()
    {
        if(!localHost||session==null||session.LobbyStarting||session.LobbyStarted)return;
        showingOverride=true;waiting.SetActive(false);footerRule.SetActive(false);addressOverridePanel.SetActive(true);
        title.text="Internet Address";subtitle.text="Manual fallback";
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-644,1080,92);SetStatus("");
        FocusButton(applyOverrideButton);
    }
    private void CloseAddressOverride()
    {
        showingOverride=false;addressOverridePanel.SetActive(false);
        if(session==null){ShowForm();return;}
        waiting.SetActive(true);footerRule.SetActive(true);status.gameObject.SetActive(true);Top(status.rectTransform,0,-785,1080,87);
        title.text=localHost?"Your Lobby":"Lobby";subtitle.text="OmniBonk";
        haveRoster=false;RefreshMembers();FocusButton(readyButton);
    }
    private RectTransform CreateButtonColumn(Transform parent,float x,float y,float height)
    {
        var column=RectChild(parent,"Buttons");Top(column,x,y,520,height);
        var layout=column.gameObject.AddComponent<VerticalLayoutGroup>();layout.spacing=26;layout.childAlignment=TextAnchor.MiddleCenter;
        layout.childControlWidth=layout.childControlHeight=layout.childForceExpandWidth=layout.childForceExpandHeight=false;
        return column;
    }
    private (TextMeshProUGUI,TextMeshProUGUI) CreateMemberRow(Transform parent,string name)
    {
        var row=RectChild(parent,name);row.sizeDelta=new Vector2(500,42);row.gameObject.AddComponent<Image>().color=Ink("#2E2721",.60f);
        var label=AddLabel(row,"",24,42);label.alignment=TextAlignmentOptions.MidlineLeft;label.richText=false;label.enableWordWrapping=false;label.overflowMode=TextOverflowModes.Ellipsis;
        Stretch(label.rectTransform);label.rectTransform.offsetMin=new Vector2(14,0);label.rectTransform.offsetMax=new Vector2(-154,0);
        var ready=AddLabel(row,"",20,42);ready.alignment=TextAlignmentOptions.MidlineRight;ready.color=new Color(.55f,.95f,.55f);
        Stretch(ready.rectTransform);ready.rectTransform.offsetMin=new Vector2(340,0);ready.rectTransform.offsetMax=new Vector2(-14,0);
        return (label,ready);
    }
    private static List<Button> ActiveButtons(params Button[] candidates)
    {
        var buttons=new List<Button>();
        foreach(var b in candidates)
        {
            var native=b==null?null:b.GetComponentInParent<MyButton>(true);
            if(native!=null&&native.gameObject.activeSelf&&b.interactable)buttons.Add(b);
        }
        return buttons;
    }
    private static Button At(List<Button> list,int i)=>list.Count==0?null:list[Mathf.Clamp(i,0,list.Count-1)];
    private static void LinkColumns(List<Button> left,List<Button> right,Button footer=null)
    {
        for(int i=0;i<left.Count;i++)Link(left[i],i>0?left[i-1]:null,i+1<left.Count?left[i+1]:footer,null,At(right,i));
        for(int i=0;i<right.Count;i++)Link(right[i],i>0?right[i-1]:null,i+1<right.Count?right[i+1]:footer,At(left,i),null);
        if(footer!=null)Link(footer,At(right,right.Count-1)??At(left,left.Count-1),null,At(left,left.Count-1),At(right,right.Count-1));
    }
    private void RefreshWaitingNavigation()
    {
        var left=localHost?ActiveButtons(copyLanButton,copyButton,publicOverrideButton):new List<Button>();
        LinkColumns(left,ActiveButtons(readyButton,startButton,optionsButton,leaveLobbyButton));
    }
    private void RefreshOptionsNavigation()
    {
        LinkColumns(ActiveButtons(optionButtons[0],optionButtons[1],optionButtons[2],optionButtons[3]),
                    ActiveButtons(optionButtons[4],optionButtons[5],optionButtons[6],optionButtons[7],renewButton),optionsBackButton);
    }

    private void BuildSafeSettings()
    {
        safeSettings=RectChild(card,"OmniSafeMenu settings").gameObject;Stretch((RectTransform)safeSettings.transform);
        var root=safeSettings.transform;
        var protection=AddLabel(root,"Protection",27,42);Top(protection.rectTransform,-SideX,-158,500,42);protection.color=Ink("#A99C86");
        var layoutTitle=AddLabel(root,"Popup position",27,42);Top(layoutTitle.rectTransform,SideX,-158,500,42);layoutTitle.color=Ink("#A99C86");
        enabledButton=MakeButton(root,"OmniBonk: ON",()=>{OmniSafeAndroidSettings.Enabled=!OmniSafeAndroidSettings.Enabled;RefreshSafeSettings();});PlaceButton(enabledButton,-SideX,-218);
        soloProtectionButton=MakeButton(root,"Solo input guard: OFF",()=>{OmniSafeAndroidSettings.SoloProtection=!OmniSafeAndroidSettings.SoloProtection;RefreshSafeSettings();});PlaceButton(soloProtectionButton,-SideX,-316);
        soloLayoutButton=MakeButton(root,"Solo layout: OFF",()=>{OmniSafeAndroidSettings.SoloLayout=!OmniSafeAndroidSettings.SoloLayout;RefreshSafeSettings();});PlaceButton(soloLayoutButton,-SideX,-414);
        soloNonBlockingButton=MakeButton(root,"Solo non-blocking: OFF",()=>{OmniSafeAndroidSettings.SoloNonBlocking=!OmniSafeAndroidSettings.SoloNonBlocking;RefreshSafeSettings();});PlaceButton(soloNonBlockingButton,-SideX,-512);
        effectsButton=MakeButton(root,"Hide reward FX: ON",()=>{OmniSafeAndroidSettings.HideEffects=!OmniSafeAndroidSettings.HideEffects;RefreshSafeSettings();});PlaceButton(effectsButton,-SideX,-610);
        resetButton=MakeButton(root,"Reset layout",()=>{OmniSafeAndroidSettings.ResetLayout();RefreshSafeSettings();});PlaceButton(resetButton,-SideX,-708);
        xValue=AddLabel(root,"X",28,40);Top(xValue.rectTransform,SideX,-217,500,40);
        xSlider=MakeSlider(root,SideX,-269,-1200f,1200f,400f,v=>ChangeLayout(0,v));
        yValue=AddLabel(root,"Y",28,40);Top(yValue.rectTransform,SideX,-347,500,40);
        ySlider=MakeSlider(root,SideX,-399,-700f,700f,0,v=>ChangeLayout(1,v));
        scaleValue=AddLabel(root,"Scale",28,40);Top(scaleValue.rectTransform,SideX,-477,500,40);
        scaleSlider=MakeSlider(root,SideX,-529,.25f,1.5f,.7f,v=>ChangeLayout(2,v));
        chestYValue=AddLabel(root,"Chest extra Y",28,40);Top(chestYValue.rectTransform,SideX,-607,500,40);
        chestYSlider=MakeSlider(root,SideX,-659,-500f,300f,-120f,v=>ChangeLayout(3,v));
        Link(enabledButton,null,soloProtectionButton,null,xSlider);Link(soloProtectionButton,enabledButton,soloLayoutButton,null,xSlider);Link(soloLayoutButton,soloProtectionButton,soloNonBlockingButton,null,ySlider);
        Link(soloNonBlockingButton,soloLayoutButton,effectsButton,null,ySlider);Link(effectsButton,soloNonBlockingButton,resetButton,null,scaleSlider);
        Link(resetButton,effectsButton,backButton,null,chestYSlider);
        Link(xSlider,null,ySlider,enabledButton,null);Link(ySlider,xSlider,scaleSlider,effectsButton,null);Link(scaleSlider,ySlider,chestYSlider,effectsButton,null);Link(chestYSlider,scaleSlider,backButton,resetButton,null);
        safeSettings.SetActive(false);
    }

    private void ShowSafeSettings()
    {
        if(session!=null)return;
        showingSettings=true;form.SetActive(false);joinPanel.SetActive(false);waiting.SetActive(false);optionsPanel.SetActive(false);addressOverridePanel.SetActive(false);footerRule.SetActive(false);status.gameObject.SetActive(false);
        title.text="OmniSafeMenu";subtitle.text="Solo options are opt-in • offsets use PC reference units";
        safeSettings.SetActive(true);VisibleButton(backButton,true);PlaceButton(backButton,0,-824);
        Link(backButton,resetButton,null);
        RefreshSafeSettings();
        if(lobbyWindow!=null){lobbyWindow.startBtn=enabledButton.GetComponentInParent<MyButton>(true);lobbyWindow.FindAllButtonsInWindow();}
        EventSystem.current?.SetSelectedGameObject(enabledButton.gameObject);
    }

    private void SetButtonLabel(Button button,string value)
    {
        var native=button.GetComponentInParent<MyButton>(true);
        var wrapper=native!=null?native.GetComponent<ButtonTextWrapper>():null;
        var label=wrapper!=null?wrapper.t_text:button.GetComponentInChildren<TextMeshProUGUI>(true);
        if(label==null||label.text==value)return;
        label.text=value;
        if(wrapper!=null)SizeTouchButton(wrapper,label,value);
    }

    private void RefreshSafeSettings()
    {
        SetButtonLabel(enabledButton,"OmniBonk: "+(OmniSafeAndroidSettings.Enabled?"ON":"OFF"));
        SetButtonLabel(soloProtectionButton,"Solo input guard: "+(OmniSafeAndroidSettings.SoloProtection?"ON":"OFF"));
        SetButtonLabel(soloLayoutButton,"Solo layout: "+(OmniSafeAndroidSettings.SoloLayout?"ON":"OFF"));
        SetButtonLabel(soloNonBlockingButton,"Solo non-blocking: "+(OmniSafeAndroidSettings.SoloNonBlocking?"ON":"OFF"));
        SetButtonLabel(effectsButton,"Hide reward FX: "+(OmniSafeAndroidSettings.HideEffects?"ON":"OFF"));
        var value=OmniSafeAndroidSettings.Layout(false);
        xSlider.SetValueWithoutNotify(value.x*1920f);ySlider.SetValueWithoutNotify(value.y*1080f);scaleSlider.SetValueWithoutNotify(value.z);chestYSlider.SetValueWithoutNotify(OmniSafeAndroidSettings.ChestExtraY);
        RefreshLayoutLabels(value);
    }

    private void RefreshLayoutLabels(Vector3 value)
    {
        xValue.text="X offset: "+Mathf.RoundToInt(value.x*1920f);
        yValue.text="Y offset: "+Mathf.RoundToInt(value.y*1080f);
        scaleValue.text="Popup scale: "+Mathf.RoundToInt(value.z*100)+"%";
        chestYValue.text="Chest extra Y: "+Mathf.RoundToInt(OmniSafeAndroidSettings.ChestExtraY);
    }

    private void ChangeLayout(int axis,float value)
    {
        OmniSafeAndroidSettings.SetDesktopLayout(axis,value);
        RefreshLayoutLabels(OmniSafeAndroidSettings.Layout(false));
    }

    private static Slider MakeSlider(Transform parent,float x,float y,float min,float max,float initial,UnityEngine.Events.UnityAction<float> onChange)
    {
        var rect=RectChild(parent,"Layout slider");Top(rect,x,y,470,72);
        var bg=RectChild(rect,"Track");Stretch(bg);bg.offsetMin=new Vector2(0,23);bg.offsetMax=new Vector2(0,-23);
        bg.gameObject.AddComponent<Image>().color=Ink("#2E2721");
        var fillArea=RectChild(rect,"Fill area");Stretch(fillArea);fillArea.offsetMin=new Vector2(28,23);fillArea.offsetMax=new Vector2(-28,-23);
        var fill=RectChild(fillArea,"Fill");Stretch(fill);var fi=fill.gameObject.AddComponent<Image>();fi.color=Ink("#A99C86");fi.raycastTarget=false;
        var handleArea=RectChild(rect,"Handle area");Stretch(handleArea);handleArea.offsetMin=new Vector2(28,0);handleArea.offsetMax=new Vector2(-28,0);
        var handle=RectChild(handleArea,"Handle");handle.anchorMin=new Vector2(0,0);handle.anchorMax=new Vector2(0,1);handle.sizeDelta=new Vector2(56,0);
        var image=handle.gameObject.AddComponent<Image>();image.color=Ink("#F2DFA6");
        var slider=rect.gameObject.AddComponent<Slider>();slider.targetGraphic=image;slider.fillRect=fill;slider.handleRect=handle;
        slider.minValue=min;slider.maxValue=max;slider.value=initial;slider.onValueChanged.AddListener(onChange);return slider;
    }

    private void SetStatus(string value){if(status!=null)status.text=value;}

    private static string DefaultHostAddress()
    {
        string saved=PlayerPrefs.GetString(HostAddressKey,"");
        string lan=FindLanAddress();
        if(!DirectInvite.IsAddress(saved,out var ip))return lan;
        var b=ip.GetAddressBytes();
        bool wasLan=b[0]==10||(b[0]==172&&b[1]>=16&&b[1]<=31)||(b[0]==192&&b[1]==168);
        return wasLan&&!string.IsNullOrEmpty(lan)?lan:saved;
    }
    private static bool IsLanAddress(string value)
    {
        if(!DirectInvite.IsAddress(value,out var ip)||IPAddress.IsLoopback(ip))return false;
        byte[] b=ip.GetAddressBytes();
        return b[0]==10||(b[0]==172&&b[1]>=16&&b[1]<=31)||(b[0]==192&&b[1]==168);
    }
    private static string FindLanAddress()
    {
#if UNITY_ANDROID && !UNITY_EDITOR
        try{
            using var unity=new AndroidJavaClass("com.unity3d.player.UnityPlayer");
            using var activity=unity.GetStatic<AndroidJavaObject>("currentActivity");
            using var cm=activity.Call<AndroidJavaObject>("getSystemService","connectivity");
            using var network=cm.Call<AndroidJavaObject>("getActiveNetwork");
            if(network!=null){
                using var props=cm.Call<AndroidJavaObject>("getLinkProperties",network);
                if(props!=null&&LocalNetworkName(props.Call<string>("getInterfaceName"))){
                    using var links=props.Call<AndroidJavaObject>("getLinkAddresses");
                    for(int i=0;i<links.Call<int>("size");i++){
                        using var link=links.Call<AndroidJavaObject>("get",i);
                        using var address=link.Call<AndroidJavaObject>("getAddress");
                        string value=address.Call<string>("getHostAddress");
                        if(IsLanAddress(value))return value;
                    }
                }
            }
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB36] Active LAN link unavailable: "+e.GetType().Name);}
        try{
            using var type=new AndroidJavaClass("java.net.NetworkInterface");
            using var ifaces=type.CallStatic<AndroidJavaObject>("getNetworkInterfaces");
            string best="";int bestPriority=-1;
            while(ifaces!=null&&ifaces.Call<bool>("hasMoreElements")){
                using var nic=ifaces.Call<AndroidJavaObject>("nextElement");
                string name=nic.Call<string>("getName");int priority=LocalInterfacePriority(name);
                if(priority<0||priority<=bestPriority||!nic.Call<bool>("isUp")||nic.Call<bool>("isLoopback"))continue;
                using var addresses=nic.Call<AndroidJavaObject>("getInetAddresses");
                while(addresses!=null&&addresses.Call<bool>("hasMoreElements")){
                    using var addr=addresses.Call<AndroidJavaObject>("nextElement");
                    string value=addr.Call<string>("getHostAddress");
                    if(!IsLanAddress(value))continue;best=value;bestPriority=priority;break;
                }
            }
            if(best.Length!=0)return best;
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB36] Android LAN interface lookup: "+e.GetType().Name);}
#endif
        try{
            string best="";int bestPriority=-1;
            foreach(var nic in NetworkInterface.GetAllNetworkInterfaces()){
                int priority=LocalInterfacePriority(nic.Name);
                if(priority<0&&nic.NetworkInterfaceType==NetworkInterfaceType.Wireless80211)priority=30;
                if(priority<0&&nic.NetworkInterfaceType==NetworkInterfaceType.Ethernet)priority=20;
                if(nic.OperationalStatus!=OperationalStatus.Up||priority<0||priority<=bestPriority)continue;
                foreach(var unicast in nic.GetIPProperties().UnicastAddresses){var ip=unicast.Address;if(ip.AddressFamily==AddressFamily.InterNetwork&&IsLanAddress(ip.ToString())){best=ip.ToString();bestPriority=priority;break;}}
            }
            return best;
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB36] managed LAN interface lookup: "+e.GetType().Name);}
        return "";
    }
    private static int LocalInterfacePriority(string name)
    {
        if(string.IsNullOrEmpty(name))return -1;
        name=name.ToLowerInvariant();
        if(name=="wlan0")return 40;
        if(name.Contains("wlan")||name.StartsWith("wifi"))return 30;
        if(name.StartsWith("eth"))return 20;
        if(name.StartsWith("ap"))return 10;
        return name.StartsWith("p2p")?0:-1;
    }
    private static bool LocalNetworkName(string name)
    {
        if(string.IsNullOrEmpty(name))return false;
        name=name.ToLowerInvariant();return name.Contains("wlan")||name.StartsWith("wifi")||name.StartsWith("eth")||name.StartsWith("ap")||name.StartsWith("swlan")||name.StartsWith("p2p");
    }
    private static string HostSecret()
    {
        var key=PlayerPrefs.GetString(SecretKey,"");
        try{if(Convert.FromBase64String(key).Length==32)return key;}catch(FormatException){}
        key=DirectSession.CreateInviteSecret();PlayerPrefs.SetString(SecretKey,key);PlayerPrefs.Save();return key;
    }
    private void Host()
    {
        if(session!=null)return;
        int port=27015;
        string configured=hostPort!=null?hostPort.text:PlayerPrefs.GetString(HostPortKey,"27015");
        if(!int.TryParse(configured,out port)||port<1||port>65535 ){SetStatus("Choose a valid UDP game port.");return;}
        PlayerPrefs.SetString(HostPortKey,port.ToString());PlayerPrefs.Save();
        internet=true;BeginRoom(new RoomPlan(true,"",port,HostSecret()),false);
    }
    private void StartPublicLookup()
    {
        StopPublicLookup();hostPublicAddress="";invite=null;publicAddressLookupFailed=false;
        // One explicit host action, one HTTPS public IPv4 check. No name, code, or game data is sent.
        try{publicLookup=UnityWebRequest.Get("https://api.ipify.org");publicLookup.timeout=6;publicLookup.redirectLimit=0;publicLookup.SendWebRequest();}
        catch(Exception e){StopPublicLookup();publicAddressLookupFailed=true;Debug.LogWarning("[OmniBonk OB36] Public address check could not start: "+e.GetType().Name);SetStatus("Internet code unavailable; LAN still works.");}
    }
    private void StopPublicLookup()
    {
        if(publicLookup!=null){publicLookup.Dispose();publicLookup=null;}
    }
    private void PollPublicLookup()
    {
        if(publicLookup==null||!publicLookup.isDone)return;
        var result=publicLookup.result;long responseCode=publicLookup.responseCode;
        var response=result==UnityWebRequest.Result.Success&&publicLookup.downloadHandler!=null?(publicLookup.downloadHandler.text??"").Trim():"";
        StopPublicLookup();
        if(DirectInvite.IsPublicAddress(response,out var parsed)){
            SetPublicAddress(parsed.ToString());Debug.Log("[OmniBonk OB36] Public IPv4 detected; Internet code available");
            if(session!=null&&session.ConnectedPeers.Count==0)SetStatus("Forward UDP "+currentRoom.Port+" for internet play; LAN needs no forwarding.");
        }else {publicAddressLookupFailed=true;Debug.LogWarning("[OmniBonk OB36] Public IPv4 lookup unavailable: "+result+" HTTP "+responseCode);if(session!=null&&session.ConnectedPeers.Count==0)SetStatus("Internet code unavailable. Set public IP manually if needed.");}
        RefreshHostAddresses();
    }
    private bool SetPublicAddress(string address)
    {
        if(currentRoom==null||!currentRoom.Host||!DirectInvite.IsPublicAddress(address,out var parsed))return false;
        publicAddressLookupFailed=false;hostPublicAddress=parsed.ToString();invite=DirectInvite.Encode(hostPublicAddress,currentRoom.Port,currentRoom.Secret);
        PlayerPrefs.SetString(HostAddressKey,hostPublicAddress);PlayerPrefs.Save();
        RefreshHostAddresses();return true;
    }
    private void ApplyPublicIpOverride()
    {
        if(hostAddress!=null&&SetPublicAddress(hostAddress.text)){StopPublicLookup();CloseAddressOverride();SetStatus("Internet invitation ready. Forward UDP "+currentRoom.Port+".");}
        else SetStatus("Enter a valid public IPv4 address.");
    }
    private void CopyLanAddress()
    {
        if(currentRoom==null||!IsLanAddress(hostLanAddress))return;
        CopyCode(DirectInvite.Encode(hostLanAddress,currentRoom.Port,currentRoom.Secret),"LAN");
    }
    private void CopyCode(string code,string mode)
    {
        if(string.IsNullOrEmpty(code))return;
        if(WriteClipboard(code)){
            Debug.Log("[OmniBonk OB36] "+mode+" code copied (content omitted)");
            SetStatus(mode+" code copied. Send the code to your friends.");
        }else SetStatus("Clipboard unavailable. Try Copy again.");
    }
    private static bool WriteClipboard(string code)
    {
#if UNITY_ANDROID && !UNITY_EDITOR
        try{
            using var unity=new AndroidJavaClass("com.unity3d.player.UnityPlayer");
            using var activity=unity.GetStatic<AndroidJavaObject>("currentActivity");
            using var manager=activity.Call<AndroidJavaObject>("getSystemService","clipboard");
            using var clipData=new AndroidJavaClass("android.content.ClipData");
            using var clip=clipData.CallStatic<AndroidJavaObject>("newPlainText","OmniBonk code",code);
            manager.Call("setPrimaryClip",clip);return true;
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB36] Native copy fallback: "+e.GetType().Name);}
#endif
        try{GUIUtility.systemCopyBuffer=code;return true;}catch(Exception){return false;}
    }
    private static string ReadClipboard()
    {
#if UNITY_ANDROID && !UNITY_EDITOR
        try{
            using var unity=new AndroidJavaClass("com.unity3d.player.UnityPlayer");
            using var activity=unity.GetStatic<AndroidJavaObject>("currentActivity");
            using var manager=activity.Call<AndroidJavaObject>("getSystemService","clipboard");
            using var clip=manager.Call<AndroidJavaObject>("getPrimaryClip");
            if(clip!=null&&clip.Call<int>("getItemCount")>0){
                using var item=clip.Call<AndroidJavaObject>("getItemAt",0);
                using var value=item.Call<AndroidJavaObject>("getText");
                if(value!=null)return value.Call<string>("toString")??"";
            }
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB36] Native paste fallback: "+e.GetType().Name);}
#endif
        return GUIUtility.systemCopyBuffer??"";
    }
    private void PasteInvite()
    {
        if(session!=null)return;
        try{
            string code=ReadClipboard().Trim();
            if(!DirectInvite.TryDecode(code,out _,out _,out _)){
                Debug.LogWarning("[OmniBonk OB36] Clipboard did not contain a valid invite (content omitted)");
                SetStatus("Copy the host's whole LAN or Internet code first.");return;
            }
            joinSecret.text=code;
            Join();
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB36] Paste failed: "+e.GetType().Name);SetStatus("Paste into the invitation field, then tap Join.");}
    }

    private void Join()
    {
        if(session!=null)return;
        string input=joinSecret.text.Trim();
        if(!DirectInvite.TryDecode(input,out var ip,out int port,out var key)){
            Debug.LogWarning("[OmniBonk OB36] Join input was not a complete invitation (content omitted)");
            SetStatus("Paste a complete LAN or Internet code, not just an IP.");return;
        }
        PlayerPrefs.SetString(GuestCodeKey,input);PlayerPrefs.Save();
        internet=!IsLanAddress(ip);
        Debug.Log("[OmniBonk OB36] Valid "+(internet?"Internet":"LAN")+" code; using direct game UDP");
        BeginRoom(new RoomPlan(false,ip,port,key,IsLanAddress(ip)?ip:null),false);
    }
    private void BeginRoom(RoomPlan room,bool retry)
    {
        currentRoom=room;localHost=room.Host;
        try
        {
            session=new DirectSession(room.Host,room.Secret,playerName()){RequireLobbyStart=true,MaxGuests=DirectSession.MaxPlayers-1};
            session.Failure+=OnFailure;session.Diagnostic+=LogConnectionDiagnostic;joinAbort=false;
            if(room.Host){
                session.StartHost(room.Port,sharedExperience==null||sharedExperience());
                session.SetHostLobbyOptions(LocalOptionFlags());
                OpenLanHost(room);StartPublicLookup();
            }else{joinDeadline=Time.unscaledTime+(retry?8:20);session.Join(room.Address,room.Port);}
            ShowWaiting(room.Host);
            SetStatus(room.Host?"Waiting for friends. Detecting internet address…":retry?"Waiting for host to return to lobby…":"Connecting to host…");
        }
        catch(Exception ex)
        {
            CancelSession();
            if(retry&&Time.unscaledTime<retryUntil){retryAt=Time.unscaledTime+2;SetStatus("Waiting for host to return to lobby…");return;}
            reconnecting=false;Debug.LogWarning("[OmniBonk OB36] Could not "+(room.Host?"host: ":"join: ")+ex.GetType().Name);if(room.Host)ShowForm();else ShowJoinForm();SetStatus("Could not "+(room.Host?"host: ":"join: ")+ex.GetType().Name);
        }
    }
    private void RenewInvite()
    {
        if(!localHost||session==null||session.ConnectedPeers.Count!=0||currentRoom==null)return;
        var old=currentRoom;CancelSession();PlayerPrefs.DeleteKey(SecretKey);
        BeginRoom(new RoomPlan(true,"",old.Port,HostSecret()),false);
        SetStatus("New invitation generated. Previous code revoked.");
    }
    private static void LogConnectionDiagnostic(string stage)=>Debug.Log("[OmniBonk OB36] [join] "+stage);
    private void OnFailure(string reason)
    {
        if(!localHost&&reason=="Disconnected from host")joinAbort=true;
        if(shown&&!reconnecting)SetStatus(reason);
    }
    private void CopyInvite(){CopyCode(invite,"Internet");}
    private void OnDestroy(){AchievementPopup.SetOmniBonkForeground(true,false);if(showingSettings)OmniSafeAndroidSettings.Save();CancelSession();RestoreChrome();if(playButton!=null)playButton.navigation=savedPlayNavigation;if(openerRoot!=null)Destroy(openerRoot);if(canvasObject!=null)Destroy(canvasObject);}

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
    private static void Rule(Transform parent,float y)=>MakeRule(parent,"Rule",y);
    private static GameObject MakeRule(Transform parent,string name,float y)
    {var r=RectChild(parent,name);Top(r,0,y,1090,2);var img=r.gameObject.AddComponent<Image>();img.color=Ink("#5A4A34",.85f);img.raycastTarget=false;return r.gameObject;}
    private void FitCard(RectTransform safe)
    {
        if(card==null)return;
        float factor=Mathf.Min(1f,Mathf.Min(safe.rect.width/(CardWidth+32),safe.rect.height/(CardHeight+32)));
        if(factor>0f)card.localScale=Vector3.one*factor;
    }
    private static void Link(Selectable button,Selectable up,Selectable down,Selectable left=null,Selectable right=null)
    {if(button==null)return;var n=button.navigation;n.mode=Navigation.Mode.Explicit;n.selectOnUp=up;n.selectOnDown=down;n.selectOnLeft=left;n.selectOnRight=right;button.navigation=n;}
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
                if(compact)SizeTouchButton(wrapper,label,text);
                else {var size=label.GetPreferredValues(text);label.rectTransform.sizeDelta=new Vector2(Mathf.Min(390,Mathf.Max(1,size.x)),label.rectTransform.sizeDelta.y);label.ForceMeshUpdate(false,false);wrapper.Refresh();}
            }
        }
        if(compact)go.transform.localScale=Vector3.one;
        go.SetActive(true);
        return b;
    }
    private static void PlaceButton(Button b,float x,float y)
    {
        // The clone may contain its Button on a child. Position the wrapper root.
        var native=b.GetComponentInParent<MyButton>(true);var rect=(RectTransform)(native!=null?native.transform:b.transform);
        var size=rect.sizeDelta;Top(rect,x,y,Mathf.Min(500,Mathf.Max(300,size.x)),Mathf.Max(ButtonHeight,size.y));
    }
    private static void SizeTouchButton(ButtonTextWrapper wrapper,TextMeshProUGUI label,string text)
    {
        label.enableWordWrapping=false;label.enableAutoSizing=false;label.fontSize=36;
        wrapper.paddingX=22;wrapper.paddingY=14;
        float width=Mathf.Clamp(label.GetPreferredValues(text).x+4,260,440);
        label.rectTransform.sizeDelta=new Vector2(width,60);
        label.enableAutoSizing=true;label.fontSizeMin=27;label.fontSizeMax=36;
        label.ForceMeshUpdate(false,false);wrapper.Refresh();
        var root=wrapper.GetComponent<RectTransform>();
        if(root!=null)root.sizeDelta=new Vector2(Mathf.Clamp(width+2*wrapper.paddingX,300,500),ButtonHeight);
    }
    private TMP_InputField MakeInput(Transform parent,string hint,string value,int limit)
    {
        var rect=RectChild(parent,hint);var bg=rect.gameObject.AddComponent<Image>();bg.color=Ink("#2E2721",.97f);
        var area=RectChild(rect,"Text area");Stretch(area);area.offsetMin=new Vector2(20,10);area.offsetMax=new Vector2(-20,-10);area.gameObject.AddComponent<RectMask2D>();
        var placeholder=AddLabel(area,hint,34,1);Stretch(placeholder.rectTransform);placeholder.alignment=TextAlignmentOptions.MidlineLeft;placeholder.color=Ink("#A99C86");placeholder.enableWordWrapping=false;
        var label=AddLabel(area,"",34,1);Stretch(label.rectTransform);label.alignment=TextAlignmentOptions.MidlineLeft;label.enableWordWrapping=false;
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

