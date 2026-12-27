#if (UNITY_ANDROID && !UNITY_EDITOR) || OMNIBONK_COMPILE_DIAGNOSTICS
using System;
using System.Net;
using System.Collections.Generic;
using UnityEngine.Localization.Components;
using System.Net.Sockets;
using System.Net.NetworkInformation;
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
    private bool haveRoster,lastConnected,lastReady,lastStarted,lastHost;
    private uint lastPeer;
    private Image backdrop;
    private RectTransform safeArea;
    private MainMenu menu;
    private DirectSession session;
    private GameObject canvasObject, safePanel, form, waiting, openerRoot;
    private Button opener, playButton, hostButton, joinButton, backButton;
    private Navigation savedPlayNavigation;
    private RectTransform card;
    private Window lobbyWindow;
    private readonly List<(CanvasGroup group,float alpha,bool interactable,bool raycasts)> hidden = new List<(CanvasGroup,float,bool,bool)>();
    private TMP_InputField hostAddress, hostPort, joinSecret;
    private Button readyButton, renewButton;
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
        Debug.Log("[OmniBonk OB33] MainMenu lobby component started");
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
        backdrop=backdropRect.gameObject.AddComponent<Image>();backdrop.color=Color.black;backdrop.enabled=false;
        var safe=RectChild(canvasObject.transform,"Display safe area");safeArea=safe;RefreshSafeArea(safe);
        safePanel=RectChild(safe,"MTLobbyPanel").gameObject;Stretch((RectTransform)safePanel.transform);
        safePanel.SetActive(false);

        // Palette and 500x785 geometry taken directly from OmniBonk's ScaffoldLobbyPanel.
        card=RectChild(safePanel.transform,"Panel");card.anchorMin=card.anchorMax=card.pivot=new Vector2(.5f,.5f);
        card.anchoredPosition=Vector2.zero;card.sizeDelta=new Vector2(500,785);
        card.gameObject.AddComponent<Image>().color=Ink("#0A0908");
        var fill=RectChild(card,"Fill");Stretch(fill);fill.offsetMin=new Vector2(3,3);fill.offsetMax=new Vector2(-3,-3);
        fill.gameObject.AddComponent<Image>().color=Ink("#1B1714",.98f);fill.GetComponent<Image>().raycastTarget=false;
        title=AddLabel(card,"Your Lobby",30,34);Top(title.rectTransform,0,-16,450,34);title.color=Ink("#F2DFA6");
        subtitle=AddLabel(card,"Private multiplayer • OB33",18,22);Top(subtitle.rectTransform,0,-54,450,22);subtitle.color=Ink("#A99C86");
        Rule(card,-82);

        form=RectChild(card,"Connection options").gameObject;Stretch((RectTransform)form.transform);
        var h=AddLabel(form.transform,"Host a lobby",24,36);Top(h.rectTransform,0,-103,450,36);h.color=Ink("#F2DFA6");
        hostAddress=MakeInput(form.transform,"Host IPv4",DefaultHostAddress(),64);Top((RectTransform)hostAddress.transform,0,-145,430,48);
        var ipHint=AddLabel(form.transform,"Internet • Enter public IPv4 and forward UDP",15,23);Top(ipHint.rectTransform,0,-196,445,23);ipHint.color=Ink("#A99C86");
        hostPort=MakeInput(form.transform,"UDP port",PlayerPrefs.GetString(HostPortKey,"27015"),5);Top((RectTransform)hostPort.transform,0,-220,430,48);hostPort.contentType=TMP_InputField.ContentType.IntegerNumber;
        hostButton=MakeButton(form.transform,"Host",Host);PlaceButton(hostButton,0,-277);
        Rule(form.transform,-340);
        var j=AddLabel(form.transform,"Join a lobby",24,36);Top(j.rectTransform,0,-348,450,36);j.color=Ink("#F2DFA6");
        joinSecret=MakeInput(form.transform,"Invitation code",PlayerPrefs.GetString(GuestCodeKey,""),64);Top((RectTransform)joinSecret.transform,0,-389,430,54);joinSecret.contentType=TMP_InputField.ContentType.Password;
        joinButton=MakeButton(form.transform,"Join",Join);PlaceButton(joinButton,112,-455);
        var paste=MakeButton(form.transform,"Paste",PasteInvite);
        PlaceButton(paste,-112,-455);
        foreach(var action in new[]{paste,joinButton})
            Top((RectTransform)action.GetComponentInParent<MyButton>(true).transform,action==paste?-112:112,-455,206,54);

        waiting=RectChild(card,"Members").gameObject;Stretch((RectTransform)waiting.transform);
        var well=RectChild(waiting.transform,"Member well");Top(well,0,-110,446,195);well.gameObject.AddComponent<Image>().color=Ink("#0E0C0A",.55f);
        inviteText=AddLabel(well,"",25,180);Top(inviteText.rectTransform,0,-8,422,178);inviteText.enableWordWrapping=true;inviteText.richText=false;
        copyButton=MakeButton(waiting.transform,"Copy invite",CopyInvite);PlaceButton(copyButton,0,-325);
        readyButton=MakeButton(waiting.transform,"Ready",ReadyOrStart);PlaceButton(readyButton,0,-400);
        renewButton=MakeButton(waiting.transform,"New invite",RenewInvite);PlaceButton(renewButton,0,-475);
        waiting.SetActive(false);
        Rule(card,-545);
        status=AddLabel(card,"",20,74);Top(status.rectTransform,0,-555,430,74);status.color=Ink("#E8B94F");status.enableWordWrapping=true;
        backButton=MakeButton(card,"Back",Back);PlaceButton(backButton,-115,-671);
        safeButton=MakeButton(form.transform,"SafeMenu",ShowSafeSettings);PlaceButton(safeButton,115,-671);
        BuildSafeSettings();BuildLan();

        // Same native window registry as the PC lobby: controller focus can't get stuck on PLAY.
        lobbyWindow=safePanel.AddComponent<Window>();lobbyWindow.startBtn=hostButton.GetComponentInParent<MyButton>(true);
        Link(hostAddress,null,hostPort);Link(hostPort,hostAddress,hostButton);Link(hostButton,hostPort,joinSecret);
        Link(joinSecret,hostButton,joinButton);Link(joinButton,joinSecret,safeButton);Link(safeButton,joinButton,backButton);Link(backButton,safeButton,null);
        Link(copyButton,null,readyButton);Link(readyButton,copyButton,renewButton);Link(renewButton,readyButton,backButton);
        Canvas.ForceUpdateCanvases();FitCard(safe);
        WindowManager.activeWindow?.FindAllButtonsInWindow();
    }
    private GameObject lanPanel,approval;
    private Button lanHost,accept,deny;
    private TMP_InputField manual,lanPort;
    private TextMeshProUGUI details;
    private LanPairing pairing;
    private const string LastLan="OmniBonk.LastLanHost";
    private float nextPoll,expires;
    private string displayed;
    private bool internet;
    private Button LanButton(Transform parent,string label,UnityEngine.Events.UnityAction click,float x,float y,float width)
    {
        var b=MakeButton(parent,label,click);
        Top((RectTransform)b.GetComponentInParent<MyButton>(true).transform,x,y,width,54);
        return b;
    }
    private void BuildLan()
    {
        lanPanel=RectChild(card,"Local Wi-Fi").gameObject;Stretch((RectTransform)lanPanel.transform);
        var root=lanPanel.transform;
        var hint=AddLabel(root,"Same Wi-Fi  •  No invitation needed",21,32);
        Top(hint.rectTransform,0,-103,440,32);
        lanHost=LanButton(root,"Host LAN",()=>StartLan(true),-74,-158,282);
        lanPort=MakeInput(root,"Port","27015",5);
        lanPort.contentType=TMP_InputField.ContentType.IntegerNumber;
        Top((RectTransform)lanPort.transform,150,-158,130,54);
        Rule(root,-240);
        var joinHint=AddLabel(root,"Enter the host IP. Add :port only if changed.",18,32);
        Top(joinHint.rectTransform,0,-262,440,32);
        manual=MakeInput(root,"Host IP or IP:port",PlayerPrefs.GetString(LastLan,""),21);
        Top((RectTransform)manual.transform,0,-303,430,54);
        LanButton(root,"Join LAN",()=>StartLan(false),0,-373,320);
        Rule(root,-448);
        LanButton(root,"Internet / invite",()=>{internet=true;ShowForm();SetStatus("Internet hosting requires forwarded UDP.");},0,-471,430);
        LanButton(root,"SafeMenu",()=>{StopPairing();lanPanel.SetActive(false);ShowSafeSettings();},115,-671,200);
        approval=RectChild(card,"LAN approval").gameObject;Stretch((RectTransform)approval.transform);
        details=AddLabel(approval.transform,"",26,220);Top(details.rectTransform,0,-103,442,220);
        details.richText=false;details.enableWordWrapping=true;
        accept=LanButton(approval.transform,"Accept",()=>DecideLan(true),0,-348,380);
        deny=LanButton(approval.transform,"Decline",()=>DecideLan(false),0,-424,380);
        approval.SetActive(false);lanPanel.SetActive(false);
    }
    private void StopPairing()
    {
        pairing?.Dispose();pairing=null;displayed=null;
    }
    private void StartLan(bool hosting)
    {
        StopPairing();
        var address=FindLanAddress();
        if(!IsLanAddress(address)){SetStatus("Connect to Wi-Fi and try again.");return;}
        int port=27015;
        if(hosting&&(!int.TryParse(lanPort.text,out port)||port<1||port>65535||port==27016))
        {SetStatus("Choose a UDP port from 1 to 65535. 27016 is reserved for approval.");return;}
        try{
            pairing=new LanPairing(address,playerName(),hosting,port);
            if(!hosting&&!pairing.Select(manual.text)){
                StopPairing();SetStatus("Enter the host Wi-Fi IP, for example 192.168.1.25.");return;
            }
            nextPoll=0;expires=Time.unscaledTime+45;ShowPairing();
        }catch(Exception){StopPairing();SetStatus("Could not open LAN. Check Wi-Fi and UDP 27016.");}
    }
    private void ShowPairing()
    {
        lanPanel.SetActive(false);approval.SetActive(true);PlaceButton(backButton,0,-671);
        SetButtonLabel(backButton,"Cancel");displayed=null;DisplayRequest();
        lobbyWindow?.FindAllButtonsInWindow();EventSystem.current?.SetSelectedGameObject(backButton.gameObject);
    }
    private void DisplayRequest()
    {
        if(displayed==pairing.PeerAddress)return;
        displayed=pairing.PeerAddress;
        bool host=pairing.Hosting,asking=pairing.Pending;
        VisibleButton(accept,host&&asking);VisibleButton(deny,host&&asking);
        string endpoint=pairing.Address+(pairing.GamePort==27015?"":":"+pairing.GamePort);
        details.text=host?(asking?pairing.Guest+" wants to join\n"+pairing.PeerAddress:
            "Your LAN address\n\n"+endpoint):"Waiting for approval…\n"+endpoint;
        SetStatus(asking?"Accept only a friend you expect.":host?"Enter this address on the other phone and tap Join LAN.":"The host can accept on their phone.");
        lobbyWindow?.FindAllButtonsInWindow();
    }
    private void DecideLan(bool allow)
    {
        if(pairing==null||!pairing.Pending)return;
        try{
            pairing.Decide(allow);
            if(!allow){DisplayRequest();return;}
            BeginRoom(new RoomPlan(true,pairing.Address,pairing.GamePort,pairing.RoomSecret,pairing.PeerAddress),false);
        }catch(Exception){CancelSession();ShowForm();SetStatus("Could not approve this request. Host again.");}
    }
    private void PollLan()
    {
        if(pairing==null||Time.unscaledTime<nextPoll)return;
        nextPoll=Time.unscaledTime+.1f;
        try{
            if(session!=null&&session.ConnectedPeers.Count!=0){StopPairing();return;}
            pairing.Poll(Time.unscaledTime);
            if(pairing.Hosting){if(session==null)DisplayRequest();return;}
            if(pairing.Declined){ShowForm();SetStatus("Host declined the request.");return;}
            if(pairing.Approved){
                var room=new RoomPlan(false,pairing.Address,pairing.GamePort,pairing.RoomSecret,pairing.Address);
                PlayerPrefs.SetString(LastLan,room.Address+(room.Port==27015?"":":"+room.Port));PlayerPrefs.Save();
                StopPairing();BeginRoom(room,false);return;
            }
            if(Time.unscaledTime>=expires){ShowForm();SetStatus("No reply. Check the host IP and Wi-Fi.");return;}
        }catch(Exception e){CancelSession();ShowForm();SetStatus("LAN unavailable ("+e.GetType().Name+"). Try Internet / invite.");}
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
        PollLan();
        if (MyInputManager.GetButtonDown(MyInputManager.UIAbort) && !manual.isFocused && !lanPort.isFocused && (hostAddress == null || !hostAddress.isFocused) && (joinSecret == null || !joinSecret.isFocused) && (hostPort == null || !hostPort.isFocused)) { Back(); return; }
        if (session == null)
        {
            if(reconnecting && currentRoom!=null && Time.unscaledTime>=retryAt)
            {
                if(Time.unscaledTime>=retryUntil){reconnecting=false;ShowForm();SetStatus("Host hasn't returned yet. Join again when ready.");}
                else BeginRoom(currentRoom,true);
            }
            return;
        }
        session.Poll();
        // A guest can leave after Start but before the native menu accepts
        // ownership. The locked host cannot accept another guest in that state.
        if(localHost && session.LobbyStarted && session.ConnectedPeers.Count==0)
        {
            var room=currentRoom;CancelSession();BeginRoom(room,false);return;
        }
        RefreshMembers();
        if (session.LobbyStarted && session.Connected && session.ConnectedPeers.Count==1)
        {
            // Stop permitting new peers before the two-device native lobby starts.
            session.AcceptingPlayers=false;
            var candidate=session;
            // Detach ownership before a synchronous scene change can invoke OnDestroy.
            session=null;
            try
            {
                lastRoom=currentRoom;returnToRoom=false;
                if (enterGameLobby(candidate)) { StopPairing(); candidate.Failure-=OnFailure; Debug.Log("[OmniBonk OB33] native character selection"); reconnecting=false; if(this!=null&&safePanel!=null) Hide(); return; }
                if(this==null){candidate.Dispose();return;}
                session=candidate; SetStatus("Game lobby is not ready yet.");
            }
            catch (Exception ex) { candidate.Dispose(); ForgetRoom(); reconnecting=false; if(this!=null){ShowForm();SetStatus("Game lobby could not start: "+ex.GetType().Name);} }
        }
        else if (!localHost && !session.Connected && Time.unscaledTime > joinDeadline)
        {
            if(reconnecting && Time.unscaledTime<retryUntil){CancelSession();retryAt=Time.unscaledTime+2;SetStatus("Waiting for host to return to lobby…");}
            else {reconnecting=false;CancelSession();ShowForm();SetStatus(internet?"Connection timed out. Check the invitation and UDP forwarding.":"LAN timed out. Check Wi-Fi and try again.");}
        }
    }

    private void Show()
    {
        Debug.Log("[OmniBonk OB33] lobby opened");
        internet=false;shown=true;HideChrome();openerRoot.SetActive(false);ShowForm();SetStatus("");
        backdrop.enabled=true;safePanel.SetActive(true);Canvas.ForceUpdateCanvases();FitCard(safeArea);lobbyWindow?.FindAllButtonsInWindow();
        EventSystem.current?.SetSelectedGameObject(lanHost.gameObject);
    }
    private void Hide()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=false;
        shown=false;if(backdrop!=null)backdrop.enabled=false;if(safePanel!=null)safePanel.SetActive(false);RestoreChrome();
        invite=null;if(inviteText!=null)inviteText.text="";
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
    private void CancelSession(){StopPairing();var current=session;session=null;if(current!=null)current.Dispose();invite=null;}
    private void ShowForm()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=false;safeSettings.SetActive(false);status.gameObject.SetActive(true);
        StopPairing();approval.SetActive(false);lanPanel.SetActive(!internet);
        title.text=internet?"Internet / invite":"Local Wi-Fi";subtitle.text="OmniBonk • OB33";
        if(!internet){
            form.SetActive(false);waiting.SetActive(false);PlaceButton(backButton,-115,-671);SetButtonLabel(backButton,"Back");
            lobbyWindow.startBtn=lanHost.GetComponentInParent<MyButton>(true);lobbyWindow.FindAllButtonsInWindow();
            EventSystem.current?.SetSelectedGameObject(lanHost.gameObject);return;
        }
        waiting.SetActive(false);form.SetActive(true);
        SetButtonLabel(backButton,"Back");PlaceButton(backButton,-115,-671);
        if(lobbyWindow!=null){lobbyWindow.startBtn=hostButton.GetComponentInParent<MyButton>(true);lobbyWindow.FindAllButtonsInWindow();}
        Link(backButton,safeButton,null);
        var nav=backButton.navigation;nav.selectOnRight=safeButton;backButton.navigation=nav;
        nav=safeButton.navigation;nav.selectOnLeft=backButton;safeButton.navigation=nav;
    }
    private void ShowWaiting(bool host)
    {
        approval.SetActive(false);lanPanel.SetActive(false);
        title.text=currentRoom.LanPeer!=null?"LAN lobby":"Private lobby";subtitle.text="OmniBonk • OB33";
        form.SetActive(false);safeSettings.SetActive(false);PlaceButton(backButton,0,-671);waiting.SetActive(true);
        haveRoster=false;RefreshMembers();SetButtonLabel(backButton,"Leave");
        if(lobbyWindow!=null){lobbyWindow.startBtn=(host&&currentRoom.LanPeer==null?copyButton:readyButton).GetComponentInParent<MyButton>(true);lobbyWindow.FindAllButtonsInWindow();}
        EventSystem.current?.SetSelectedGameObject((host&&currentRoom.LanPeer==null?copyButton:backButton).gameObject);
    }

    private static void VisibleButton(Button button,bool value)
    {var root=button.GetComponentInParent<MyButton>(true);if(root!=null&&root.gameObject.activeSelf!=value)root.gameObject.SetActive(value);}

    private void RefreshMembers()
    {
        if(waiting==null||!waiting.activeSelf)return;
        bool connected=session!=null&&session.Connected&&session.ConnectedPeers.Count==1;
        bool ready=connected&&session.GuestLobbyReady;
        bool started=connected&&session.LobbyStarted;
        uint peerId=connected?session.ConnectedPeers[0]:0;
        if(haveRoster&&lastConnected==connected&&lastReady==ready&&lastStarted==started&&lastHost==localHost&&lastPeer==peerId)return;
        haveRoster=true;lastConnected=connected;lastReady=ready;lastStarted=started;lastHost=localHost;lastPeer=peerId;
        string hostName=localHost?(session?.PlayerName??playerName()):(connected?session.HostName:"Host");
        string guestName=localHost?(connected?GuestName(session):"Waiting for friend…"):(session?.PlayerName??playerName());
        var roster=hostName+"  (Host)\n"+guestName+(connected?"  ("+(ready?"Ready":"Not ready")+")":"");
        
        inviteText.text=roster;
        VisibleButton(copyButton,localHost&&currentRoom.LanPeer==null);VisibleButton(renewButton,localHost&&!connected&&currentRoom.LanPeer==null);VisibleButton(readyButton,localHost||connected);
        SetButtonLabel(readyButton,localHost?"Start game":(ready?"Not ready":"Ready"));
        bool canAct=connected&&!started&&(!localHost||ready);
        var native=readyButton.GetComponentInParent<MyButton>(true);
        if(native!=null)native.SetInteractable(canAct);else readyButton.interactable=canAct;
        if(currentRoom.LanPeer!=null){
            Link(readyButton,null,backButton);Link(backButton,connected?readyButton:null,null);
        }else{
        Link(copyButton,null,connected?(ready?readyButton:backButton):renewButton);Link(readyButton,localHost?copyButton:null,backButton);
        Link(renewButton,copyButton,backButton);Link(backButton,localHost?(connected?(ready?readyButton:copyButton):renewButton):(connected?readyButton:null),null);
        }
        lobbyWindow?.FindAllButtonsInWindow();
        if(!localHost&&connected&&!started&&EventSystem.current?.currentSelectedGameObject==backButton.gameObject)EventSystem.current.SetSelectedGameObject(readyButton.gameObject);
        if(connected&&!started)SetStatus(localHost?(ready?"Your friend is ready. Start when you want.":"Waiting for your friend to ready up."):(ready?"Ready. Waiting for the host.":"Ready up when you're ready."));
    }
    private static string GuestName(DirectSession current)
    {
        foreach(var peer in current.GetMatchInfo().Peers)if(peer.IsHost!=true)return peer.Name;
        return "Friend";
    }
    private void ReadyOrStart()
    {
        if(session==null)return;
        if(localHost){if(!session.TryStartLobby())SetStatus("Your friend must be ready first.");}
        else session.SetGuestLobbyReady(!session.GuestLobbyReady);
        RefreshMembers();
    }
    private void Back()
    {
        if(showingSettings||approval.activeSelf||waiting.activeSelf||internet){
            if(internet&&!showingSettings&&!waiting.activeSelf)internet=false;
            reconnecting=false;CancelSession();currentRoom=null;ForgetRoom();ShowForm();SetStatus("");
        }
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
        if(lobbyWindow!=null){lobbyWindow.startBtn=enabledButton.GetComponentInParent<MyButton>(true);lobbyWindow.FindAllButtonsInWindow();}
        EventSystem.current?.SetSelectedGameObject(enabledButton.gameObject);
    }

    private void SetButtonLabel(Button button,string value)
    {
        var native=button.GetComponentInParent<MyButton>(true);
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
        string fallback="";
        try
        {
            foreach(var nic in NetworkInterface.GetAllNetworkInterfaces())
            {
                if(nic.OperationalStatus!=OperationalStatus.Up)continue;
                foreach(var unicast in nic.GetIPProperties().UnicastAddresses)
                {
                    var ip=unicast.Address;if(ip.AddressFamily!=AddressFamily.InterNetwork || !IsLanAddress(ip.ToString()))continue;
                    if(nic.Name.StartsWith("wlan",StringComparison.OrdinalIgnoreCase)||nic.NetworkInterfaceType==NetworkInterfaceType.Wireless80211)return ip.ToString();
                    if(fallback.Length==0)fallback=ip.ToString();
                }
            }
        }
        catch(Exception){}
#if UNITY_ANDROID && !UNITY_EDITOR
        // Some Android managed runtimes forbid the .NET interface enumeration.
        // Query the platform's own local addresses instead, without a network request.
        try
        {
            using var type=new AndroidJavaClass("java.net.NetworkInterface");
            using var ifaces=type.CallStatic<AndroidJavaObject>("getNetworkInterfaces");
            while(ifaces!=null&&ifaces.Call<bool>("hasMoreElements"))
            {
                using var nic=ifaces.Call<AndroidJavaObject>("nextElement");
                string name=nic.Call<string>("getName");
                if(!nic.Call<bool>("isUp")||nic.Call<bool>("isLoopback"))continue;
                using var addresses=nic.Call<AndroidJavaObject>("getInetAddresses");
                while(addresses!=null&&addresses.Call<bool>("hasMoreElements"))
                {
                    using var addr=addresses.Call<AndroidJavaObject>("nextElement");
                    string value=addr.Call<string>("getHostAddress");
                    if(!IsLanAddress(value))continue;
                    if(name!=null&&name.StartsWith("wlan",StringComparison.OrdinalIgnoreCase))return value;
                    if(fallback.Length==0)fallback=value;
                }
            }
        }
        catch(Exception){}
#endif
        return fallback;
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
        if(!DirectInvite.IsAddress(hostAddress.text,out var ip)||!int.TryParse(hostPort.text,out int port)||port<1||port>65535)
        {SetStatus("Enter a reachable IPv4 address and valid UDP port.");return;}
        string address=ip.ToString();
        PlayerPrefs.SetString(HostAddressKey,address);PlayerPrefs.SetString(HostPortKey,port.ToString());PlayerPrefs.Save();
        BeginRoom(new RoomPlan(true,address,port,HostSecret()),false);
    }
    private void PasteInvite()
    {
        try {
            string code=(GUIUtility.systemCopyBuffer??"").Trim();
            if(!DirectInvite.TryDecode(code,out _,out _,out _)){SetStatus("Copy the complete OB1 invitation first.");return;}
            joinSecret.SetTextWithoutNotify(code);
            SetStatus("Invitation pasted. Tap Join.");
        } catch(Exception){SetStatus("Clipboard unavailable. Paste into the invitation field.");}
    }
    private void Join()
    {
        if(session!=null)return;
        if(!DirectInvite.TryDecode(joinSecret.text,out var ip,out int port,out var key)){SetStatus("Paste the host's complete invitation code.");return;}
        PlayerPrefs.SetString(GuestCodeKey,joinSecret.text.Trim());PlayerPrefs.Save();
        BeginRoom(new RoomPlan(false,ip,port,key),false);
    }
    private void BeginRoom(RoomPlan room,bool retry)
    {
        currentRoom=room;localHost=room.Host;
        try
        {
            session=new DirectSession(room.Host,room.Secret,playerName()){RequireLobbyStart=true,MaxGuests=1};
            session.Failure+=OnFailure;
            if(room.Host){if(room.LanPeer!=null)session.ApprovedLanGuest=IPAddress.Parse(room.LanPeer);else invite=DirectInvite.Encode(room.Address,room.Port,room.Secret);session.StartHost(room.Port,sharedExperience==null||sharedExperience());}
            else{joinDeadline=Time.unscaledTime+(retry?8:20);session.Join(room.Address,room.Port);}
            ShowWaiting(room.Host);
            SetStatus(room.Host&&room.LanPeer!=null?"Waiting for the approved guest…":room.Host?"Invite ready. Copy it to your friend.":retry?"Waiting for host to return to lobby…":"Connecting to host…");
        }
        catch(Exception ex)
        {
            CancelSession();
            if(retry&&Time.unscaledTime<retryUntil){retryAt=Time.unscaledTime+2;SetStatus("Waiting for host to return to lobby…");return;}
            reconnecting=false;ShowForm();SetStatus("Could not "+(room.Host?"host: ":"join: ")+ex.GetType().Name);
        }
    }
    private void RenewInvite()
    {
        if(!localHost||session==null||session.ConnectedPeers.Count!=0||currentRoom==null||currentRoom.LanPeer!=null)return;
        var old=currentRoom;CancelSession();PlayerPrefs.DeleteKey(SecretKey);
        BeginRoom(new RoomPlan(true,old.Address,old.Port,HostSecret()),false);
        SetStatus("New invitation generated. Previous code revoked.");
    }
    private void OnFailure(string reason){if(shown&&!reconnecting)SetStatus(reason);}
    private void CopyInvite(){if(!string.IsNullOrEmpty(invite)){GUIUtility.systemCopyBuffer=invite;SetStatus("Invitation copied. Send it only to your friend.");}}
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
        var native=b.GetComponentInParent<MyButton>(true);var rect=(RectTransform)(native!=null?native.transform:b.transform);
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

