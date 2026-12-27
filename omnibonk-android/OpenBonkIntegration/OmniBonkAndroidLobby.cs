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
        internal string PairedLanAddress,PairedLanSecret;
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
    private GameObject canvasObject, safePanel, form, joinPanel, waiting, openerRoot, optionsPanel, addressOverridePanel;
    private RectTransform waitingColumn;
    private GameObject footerRule;
    private Button opener, playButton, hostButton, openJoinButton, joinButton, backButton, pasteButton;
    private Button copyLanButton, startButton, optionsButton, leaveLobbyButton, optionsBackButton, publicOverrideButton, applyOverrideButton;
    private Button landingOptionsButton;
    private readonly Button[] optionButtons=new Button[7];
    private Navigation savedPlayNavigation;
    private RectTransform card;
    private Window lobbyWindow;
    private readonly List<(CanvasGroup group,float alpha,bool interactable,bool raycasts)> hidden = new List<(CanvasGroup,float,bool,bool)>();
    private TMP_InputField hostAddress, hostPort, joinSecret;
    private Button readyButton, renewButton;
    private TextMeshProUGUI status, hostNameText, hostReadyText, guestNameText, guestReadyText, lanAddressText, wanAddressText, endpointHeading;
    private bool lastHostReady, showingJoin, showingOptions, showingOverride;
    private string invite;
    private bool shown;
    private float joinDeadline;
    private bool localHost;
    private string hostLanAddress="",hostPublicAddress="";
    private UnityWebRequest publicLookup;
    private bool publicAddressLookupFailed;
    private bool lanAuthorized;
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
        Debug.Log("[OmniBonk OB34] MainMenu lobby component started");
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

        // Original panel layout: one centered button column rather than separate LAN/WAN forms.
        form=RectChild(card,"Main actions").gameObject;Stretch((RectTransform)form.transform);
        var mainColumn=CreateButtonColumn(form.transform,-170,390);
        hostButton=MakeButton(mainColumn,"Host",Host);
        openJoinButton=MakeButton(mainColumn,"Join",ShowJoinForm);
        landingOptionsButton=MakeButton(mainColumn,"Options",ShowNetplayOptions);
        safeButton=MakeButton(mainColumn,"SafeMenu",ShowSafeSettings);
        var portHint=AddLabel(form.transform,"UDP port",18,24);Top(portHint.rectTransform,0,-580,440,24);portHint.color=Ink("#A99C86");
        hostPort=MakeInput(form.transform,"UDP port",PlayerPrefs.GetString(HostPortKey,"27015"),5);
        hostPort.contentType=TMP_InputField.ContentType.IntegerNumber;Top((RectTransform)hostPort.transform,0,-608,190,48);

        joinPanel=RectChild(card,"Join code").gameObject;Stretch((RectTransform)joinPanel.transform);
        var joinHint=AddLabel(joinPanel.transform,"Enter the host's LAN IP or invitation code",20,52);Top(joinHint.rectTransform,0,-138,438,52);joinHint.enableWordWrapping=true;
        joinSecret=MakeInput(joinPanel.transform,"LAN IP / invitation code",PlayerPrefs.GetString(GuestCodeKey,PlayerPrefs.GetString(LastLan,"")),64);
        Top((RectTransform)joinSecret.transform,0,-208,430,54);joinSecret.contentType=TMP_InputField.ContentType.Standard;
        var joinColumn=CreateButtonColumn(joinPanel.transform,-290,142);
        pasteButton=MakeButton(joinColumn,"Paste",PasteInvite);
        joinButton=MakeButton(joinColumn,"Join",Join);
        joinPanel.SetActive(false);

        // The pinned OmniBonk ScaffoldLobbyPanel uses a 446x195 well with six 28-unit rows,
        // 6-unit padding and 3-unit spacing. The direct port supports two players; the spare
        // room is used for LAN / Internet addresses rather than a made-up roster string.
        waiting=RectChild(card,"Lobby").gameObject;Stretch((RectTransform)waiting.transform);
        var well=RectChild(waiting.transform,"Members");Top(well,0,-90,446,195);well.gameObject.AddComponent<Image>().color=Ink("#0E0C0A",.55f);
        var members=well.gameObject.AddComponent<VerticalLayoutGroup>();members.padding=new RectOffset(6,6,6,6);members.spacing=3;members.childAlignment=TextAnchor.UpperCenter;
        members.childControlWidth=members.childForceExpandWidth=true;members.childControlHeight=members.childForceExpandHeight=false;
        (hostNameText,hostReadyText)=CreateMemberRow(well,"Host member");
        (guestNameText,guestReadyText)=CreateMemberRow(well,"Guest member");
        endpointHeading=AddLabel(well,"Share with your friend",18,28);endpointHeading.color=Ink("#A99C86");
        lanAddressText=AddLabel(well,"",18,28);lanAddressText.richText=false;
        wanAddressText=AddLabel(well,"",18,28);wanAddressText.richText=false;
        waitingColumn=CreateButtonColumn(waiting.transform,-333,430);
        copyLanButton=MakeButton(waitingColumn,"Copy LAN",CopyLanAddress);
        copyButton=MakeButton(waitingColumn,"Copy Code",CopyInvite);
        publicOverrideButton=MakeButton(waitingColumn,"Set Internet IP",ShowAddressOverride);
        renewButton=MakeButton(waitingColumn,"New Code",RenewInvite);
        readyButton=MakeButton(waitingColumn,"Ready",ReadyOrStart);
        startButton=MakeButton(waitingColumn,"Start",StartGame);
        optionsButton=MakeButton(waitingColumn,"Options",ShowNetplayOptions);
        leaveLobbyButton=MakeButton(waitingColumn,"Leave Lobby",Back);
        waiting.SetActive(false);

        footerRule=MakeRule(card,"FooterRule",-323);
        status=AddLabel(card,"",18,52);Top(status.rectTransform,0,-685,430,52);status.color=Ink("#E8B94F");status.enableWordWrapping=true;status.enableAutoSizing=true;status.fontSizeMin=14;status.fontSizeMax=18;
        backButton=MakeButton(card,"Back",Back);PlaceButton(backButton,0,-700);
        BuildNetplayOptions();BuildAddressOverride();BuildSafeSettings();

        // Native window registry: the cloned MyButton components retain controller navigation.
        lobbyWindow=safePanel.AddComponent<Window>();lobbyWindow.startBtn=hostButton.GetComponentInParent<MyButton>(true);
        Link(hostButton,null,openJoinButton);Link(openJoinButton,hostButton,landingOptionsButton);Link(landingOptionsButton,openJoinButton,safeButton);
        Link(safeButton,landingOptionsButton,hostPort);Link(hostPort,safeButton,backButton);
        Link(joinSecret,null,pasteButton);Link(pasteButton,joinSecret,joinButton);Link(joinButton,pasteButton,backButton);
        RefreshButtonNavigation(waitingColumn);
        Canvas.ForceUpdateCanvases();FitCard(safe);
        WindowManager.activeWindow?.FindAllButtonsInWindow();
    }
    private LanPairing pairing;
    private const string LastLan="OmniBonk.LastLanHost";
    private float nextPoll,expires;
    private bool internet;
    private void StopPairing()
    {
        pairing?.Dispose();pairing=null;
    }
    private void StartLanGuest(string endpoint)
    {
        StopPairing();
        string address=FindLanAddress();
        if(!IsLanAddress(address)){SetStatus("Connect to the same Wi-Fi first.");return;}
        try{
            pairing=new LanPairing(address,playerName(),false);
            if(!pairing.Select(endpoint.Trim())){StopPairing();SetStatus("Enter the host's local Wi-Fi IPv4 address (or IP:port).");return;}
            localHost=false;internet=false;nextPoll=0;expires=Time.unscaledTime+45;
            SetStatus("Connecting over Wi-Fi…");
            Debug.Log("[OmniBonk OB34] LAN join requested");
        }catch(Exception e){StopPairing();Debug.LogWarning("[OmniBonk OB34] LAN setup failed: "+e.GetType().Name);SetStatus("Could not open LAN: "+e.GetType().Name);}
    }
    private void PollLan()
    {
        if(pairing==null||Time.unscaledTime<nextPoll)return;
        nextPoll=Time.unscaledTime+.1f;
        try{
            if(session!=null&&session.ConnectedPeers.Count!=0){StopPairing();return;}
            pairing.Poll(Time.unscaledTime);
            if(pairing.Hosting){
                if(session!=null&&pairing.Approved&&!lanAuthorized){
                    currentRoom.PairedLanAddress=pairing.PeerAddress;currentRoom.PairedLanSecret=pairing.RoomSecret;
                    session.AuthorizeLanGuest(IPAddress.Parse(currentRoom.PairedLanAddress),currentRoom.PairedLanSecret);
                    lanAuthorized=true;expires=Time.unscaledTime+25;
                    Debug.Log("[OmniBonk OB34] LAN credentials paired");
                }else if(lanAuthorized&&Time.unscaledTime>=expires){
                    // Release an abandoned pairing request without restarting the WAN room.
                    StopPairing();OpenLanHost(currentRoom);
                }
                return;
            }
            if(pairing.Approved){
                var room=new RoomPlan(false,pairing.Address,pairing.GamePort,pairing.RoomSecret,pairing.Address);
                PlayerPrefs.SetString(LastLan,room.Address+(room.Port==27015?"":":"+room.Port));PlayerPrefs.SetString(GuestCodeKey,room.Address+(room.Port==27015?"":":"+room.Port));PlayerPrefs.Save();
                StopPairing();Debug.Log("[OmniBonk OB34] LAN guest received credentials");BeginRoom(room,false);return;
            }
            if(Time.unscaledTime>=expires){StopPairing();SetStatus("No LAN reply. Check both phones are on the same Wi-Fi; guest isolation must be off.");Debug.LogWarning("[OmniBonk OB34] LAN pairing timed out");}
        }catch(Exception e){
            bool hosting=pairing!=null&&pairing.Hosting;StopPairing();
            Debug.LogWarning("[OmniBonk OB34] LAN pairing failed: "+e.GetType().Name);
            SetStatus(hosting?"LAN setup unavailable; internet invitation still works.":"LAN pairing failed ("+e.GetType().Name+").");
        }
    }
    private void OpenLanHost(RoomPlan room)
    {
        StopPairing();lanAuthorized=false;
        hostLanAddress=FindLanAddress();
        if(!IsLanAddress(hostLanAddress))return;
        try{pairing=new LanPairing(hostLanAddress,playerName(),true,room.Port);nextPoll=0;Debug.Log("[OmniBonk OB34] LAN listener available");}
        catch(Exception e){StopPairing();Debug.LogWarning("[OmniBonk OB34] LAN listener unavailable: "+e.GetType().Name);}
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
        PollLan();PollPublicLookup();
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
        if(localHost&&hadPeer&&session.ConnectedPeers.Count==0&&!session.LobbyStarted)OpenLanHost(currentRoom);
        if(showingOptions&&!localHost&&lastDisplayedOptions!=session.LobbyOptionFlags)RefreshNetplayOptions();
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
                if (enterGameLobby(candidate)) { StopPublicLookup(); StopPairing(); candidate.Failure-=OnFailure; Debug.Log("[OmniBonk OB34] native character selection"); reconnecting=false; if(this!=null&&safePanel!=null) Hide(); return; }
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
        Debug.Log("[OmniBonk OB34] lobby opened");
        shown=true;HideChrome();openerRoot.SetActive(false);ShowForm();SetStatus("");
        backdrop.enabled=true;safePanel.SetActive(true);Canvas.ForceUpdateCanvases();FitCard(safeArea);lobbyWindow?.FindAllButtonsInWindow();
        EventSystem.current?.SetSelectedGameObject(hostButton.gameObject);
    }
    private void Hide()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=false;
        shown=false;if(backdrop!=null)backdrop.enabled=false;if(safePanel!=null)safePanel.SetActive(false);RestoreChrome();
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
    private void CancelSession(){StopPublicLookup();StopPairing();var current=session;session=null;if(current!=null)current.Dispose();invite=null;}
    private void ShowForm()
    {
        if(showingSettings)OmniSafeAndroidSettings.Save();
        showingSettings=showingJoin=showingOptions=showingOverride=false;
        safeSettings.SetActive(false);optionsPanel.SetActive(false);joinPanel.SetActive(false);addressOverridePanel.SetActive(false);waiting.SetActive(false);form.SetActive(true);
        title.text="OmniBonk";subtitle.text="Multiplayer";footerRule.SetActive(false);
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-660,430,38);
        VisibleButton(backButton,true);SetButtonLabel(backButton,"Back");PlaceButton(backButton,0,-710);
        Link(backButton,hostPort,null);FocusButton(hostButton);
    }
    private void ShowJoinForm()
    {
        showingJoin=true;form.SetActive(false);waiting.SetActive(false);optionsPanel.SetActive(false);joinPanel.SetActive(true);
        title.text="Join Lobby";subtitle.text="OmniBonk";footerRule.SetActive(false);
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-470,430,74);
        VisibleButton(backButton,true);SetButtonLabel(backButton,"Back");PlaceButton(backButton,0,-700);
        Link(backButton,joinButton,null);SetStatus("");FocusButton(pasteButton);
    }
    private void ShowWaiting(bool host)
    {
        showingJoin=showingOptions=showingOverride=false;addressOverridePanel.SetActive(false);
        form.SetActive(false);joinPanel.SetActive(false);optionsPanel.SetActive(false);safeSettings.SetActive(false);
        VisibleButton(backButton,false);waiting.SetActive(true);footerRule.SetActive(true);
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-292,430,30);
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
        bool connected=session!=null&&session.Connected&&session.ConnectedPeers.Count==1;
        bool ready=connected&&session.GuestLobbyReady;
        bool hostReady=session!=null&&session.HostLobbyReady;
        bool started=connected&&session.LobbyStarted;
        uint peerId=connected?session.ConnectedPeers[0]:0;
        if(haveRoster&&lastConnected==connected&&lastReady==ready&&lastStarted==started&&lastHost==localHost&&lastPeer==peerId&&lastHostReady==hostReady)return;
        haveRoster=true;lastConnected=connected;lastReady=ready;lastStarted=started;lastHost=localHost;lastPeer=peerId;lastHostReady=hostReady;
        string hostName=localHost?(session?.PlayerName??playerName()):(connected?session.HostName:"Host");
        string guestName=localHost?(connected?GuestName(session):"Waiting for friend…"):(session?.PlayerName??playerName());
        hostNameText.text=hostName+" (host)"+(localHost?" (you)":"");hostNameText.color=localHost?new Color(1f,.95f,.6f):Color.white;
        guestNameText.text=guestName+(!localHost?" (you)":"");guestNameText.color=!localHost?new Color(1f,.95f,.6f):Color.white;
        hostReadyText.text=hostReady?"READY":"";
        guestReadyText.text=ready?"READY":"";
        RefreshHostAddresses();
        VisibleButton(readyButton,localHost||connected);VisibleButton(startButton,localHost);VisibleButton(optionsButton,true);VisibleButton(leaveLobbyButton,true);
        SetButtonLabel(readyButton,(localHost?hostReady:ready)?"Not Ready":"Ready");
        InteractableButton(readyButton,!started&&(localHost||connected));
        InteractableButton(startButton,connected&&!started&&ready&&hostReady);
        InteractableButton(optionsButton,!started);
        RefreshButtonNavigation(waitingColumn);lobbyWindow?.FindAllButtonsInWindow();
        if(!localHost&&connected&&!started&&EventSystem.current?.currentSelectedGameObject==leaveLobbyButton.gameObject)FocusButton(readyButton);
        if(connected&&!started)SetStatus(localHost?(ready?(hostReady?"Everyone is ready.":"Ready up before starting."):"Waiting for your friend to ready up."):(ready?"Ready. Waiting for the host.":"Ready up when you're ready."));
    }
    private void RefreshHostAddresses()
    {
        if(lanAddressText==null||wanAddressText==null)return;
        endpointHeading.gameObject.SetActive(localHost);lanAddressText.gameObject.SetActive(localHost);wanAddressText.gameObject.SetActive(localHost);
        bool canCopyWan=localHost&&!string.IsNullOrEmpty(invite);
        VisibleButton(copyLanButton,localHost);VisibleButton(copyButton,localHost&&(canCopyWan||!publicAddressLookupFailed));
        VisibleButton(publicOverrideButton,localHost&&!canCopyWan&&publicAddressLookupFailed);
        VisibleButton(renewButton,canCopyWan&&(session==null||session.ConnectedPeers.Count==0));
        if(!localHost)return;
        lanAddressText.text="LAN: "+(string.IsNullOrEmpty(hostLanAddress)?"Wi-Fi unavailable":hostLanAddress+(currentRoom!=null&&currentRoom.Port!=27015?":"+currentRoom.Port:""));
        wanAddressText.text="Internet: "+(string.IsNullOrEmpty(hostPublicAddress)?(publicAddressLookupFailed?"Unavailable": "Detecting public address…"):hostPublicAddress+(currentRoom!=null?":"+currentRoom.Port:""));
        InteractableButton(copyLanButton,!string.IsNullOrEmpty(hostLanAddress));
        InteractableButton(copyButton,!string.IsNullOrEmpty(invite));
        InteractableButton(renewButton,!string.IsNullOrEmpty(invite));
        RefreshButtonNavigation(waitingColumn);
        lobbyWindow?.FindAllButtonsInWindow();
    }
    private static string GuestName(DirectSession current)
    {
        foreach(var peer in current.GetMatchInfo().Peers)if(peer.IsHost!=true)return peer.Name;
        return "Friend";
    }
    private void ReadyOrStart()
    {
        if(session==null||session.LobbyStarted)return;
        if(localHost)session.SetHostLobbyReady(!session.HostLobbyReady);
        else session.SetGuestLobbyReady(!session.GuestLobbyReady);
        RefreshMembers();
    }
    private void StartGame()
    {
        if(session==null||!localHost||!session.HostLobbyReady)return;
        if(!session.TryStartLobby(ModConfig.EnabledSharedExperience.Value))SetStatus("Your friend must be ready first.");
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
        var column=CreateButtonColumn(optionsPanel.transform,-100,650);
        string[] labels={"Saves","Shared XP","No Proj. Cap","No Enemy Cap","Skip Chest Anim","Duo Shrines","Endless"};
        for(int i=0;i<labels.Length;i++)
        {
            int option=i;optionButtons[i]=MakeButton(column,labels[i]+": OFF",()=>ToggleNetplayOption(option));
        }
        optionsBackButton=MakeButton(column,"Back",CloseNetplayOptions);
        optionsPanel.SetActive(false);
    }
    private bool CanEditHostSettings=>session==null||localHost;
    private byte lastDisplayedOptions;
    private byte LocalOptionFlags()
    {
        byte flags=0;for(int i=1;i<=6;i++)if(ReadOption(i))flags|=(byte)(1<<(i-1));return flags;
    }
    private bool ReadOption(int i)
    {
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
        string[] labels={"Saves","Shared XP","No Proj. Cap","No Enemy Cap","Skip Chest Anim","Duo Shrines","Endless"};
        for(int i=0;i<labels.Length;i++)
        {
            bool editable=i==0||CanEditHostSettings;
            SetButtonLabel(optionButtons[i],labels[i]+": "+(ReadOption(i)?"ON":"OFF"));
            InteractableButton(optionButtons[i],editable);
        }
        RefreshButtonNavigation(optionsBackButton.GetComponentInParent<MyButton>(true).transform.parent);
        lobbyWindow?.FindAllButtonsInWindow();
    }
    private void ShowNetplayOptions()
    {
        if(session!=null&&session.LobbyStarted)return;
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
        waiting.SetActive(true);footerRule.SetActive(true);status.gameObject.SetActive(true);Top(status.rectTransform,0,-292,430,30);
        title.text=localHost?"Your Lobby":"Lobby";subtitle.text="OmniBonk";
        haveRoster=false;RefreshMembers();FocusButton(optionsButton);
    }
    private void BuildAddressOverride()
    {
        addressOverridePanel=RectChild(card,"Manual Internet Address").gameObject;Stretch((RectTransform)addressOverridePanel.transform);
        var note=AddLabel(addressOverridePanel.transform,"Automatic public IP detection failed. Enter your router's public IPv4 address.",20,94);
        Top(note.rectTransform,0,-140,438,94);note.enableWordWrapping=true;
        hostAddress=MakeInput(addressOverridePanel.transform,"Public IPv4",PlayerPrefs.GetString(HostAddressKey,""),64);
        Top((RectTransform)hostAddress.transform,0,-250,430,54);
        var column=CreateButtonColumn(addressOverridePanel.transform,-330,142);
        applyOverrideButton=MakeButton(column,"Apply",ApplyPublicIpOverride);
        var cancel=MakeButton(column,"Back",CloseAddressOverride);
        Link(hostAddress,null,applyOverrideButton);Link(applyOverrideButton,hostAddress,cancel);Link(cancel,applyOverrideButton,null);
        addressOverridePanel.SetActive(false);
    }
    private void ShowAddressOverride()
    {
        if(!localHost||session==null||session.LobbyStarted)return;
        showingOverride=true;waiting.SetActive(false);footerRule.SetActive(false);addressOverridePanel.SetActive(true);
        title.text="Internet Address";subtitle.text="Manual fallback";
        status.gameObject.SetActive(true);Top(status.rectTransform,0,-500,430,74);SetStatus("");
        FocusButton(applyOverrideButton);
    }
    private void CloseAddressOverride()
    {
        showingOverride=false;addressOverridePanel.SetActive(false);
        if(session==null){ShowForm();return;}
        waiting.SetActive(true);footerRule.SetActive(true);status.gameObject.SetActive(true);Top(status.rectTransform,0,-292,430,30);
        title.text=localHost?"Your Lobby":"Lobby";subtitle.text="OmniBonk";
        haveRoster=false;RefreshMembers();FocusButton(readyButton);
    }
    private RectTransform CreateButtonColumn(Transform parent,float y,float height)
    {
        var column=RectChild(parent,"Buttons");Top(column,0,y,450,height);
        var layout=column.gameObject.AddComponent<VerticalLayoutGroup>();layout.spacing=10;layout.childAlignment=TextAnchor.MiddleCenter;
        layout.childControlWidth=layout.childControlHeight=layout.childForceExpandWidth=layout.childForceExpandHeight=false;
        return column;
    }
    private (TextMeshProUGUI,TextMeshProUGUI) CreateMemberRow(Transform parent,string name)
    {
        var row=RectChild(parent,name);row.sizeDelta=new Vector2(434,28);row.gameObject.AddComponent<Image>().color=Ink("#2E2721",.60f);
        var label=AddLabel(row,"",19,28);label.alignment=TextAlignmentOptions.MidlineLeft;label.richText=false;label.enableWordWrapping=false;label.overflowMode=TextOverflowModes.Ellipsis;
        Stretch(label.rectTransform);label.rectTransform.offsetMin=new Vector2(12,0);label.rectTransform.offsetMax=new Vector2(-150,0);
        var ready=AddLabel(row,"",17,28);ready.alignment=TextAlignmentOptions.MidlineRight;ready.color=new Color(.55f,.95f,.55f);
        Stretch(ready.rectTransform);ready.rectTransform.offsetMin=new Vector2(290,0);ready.rectTransform.offsetMax=new Vector2(-14,0);
        return (label,ready);
    }
    private static void RefreshButtonNavigation(Transform parent)
    {
        var ordered=new List<Button>();
        for(int i=0;i<parent.childCount;i++)
        {
            var child=parent.GetChild(i);if(!child.gameObject.activeSelf)continue;
            var button=child.GetComponentInChildren<Button>(true);if(button!=null&&button.interactable)ordered.Add(button);
        }
        for(int i=0;i<ordered.Count;i++)Link(ordered[i],i>0?ordered[i-1]:null,i+1<ordered.Count?ordered[i+1]:null);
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
        showingSettings=true;form.SetActive(false);joinPanel.SetActive(false);waiting.SetActive(false);optionsPanel.SetActive(false);addressOverridePanel.SetActive(false);footerRule.SetActive(false);status.gameObject.SetActive(false);
        title.text="OmniSafeMenu";subtitle.text="Touch and popup layout";
        safeSettings.SetActive(true);VisibleButton(backButton,true);PlaceButton(backButton,0,-671);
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
        label.text=value;label.fontSize=30;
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
        // Prefer Android's active WLAN/hotspot/ethernet interface over cellular/VPN.
#if UNITY_ANDROID && !UNITY_EDITOR
        try
        {
            using var type=new AndroidJavaClass("java.net.NetworkInterface");
            using var ifaces=type.CallStatic<AndroidJavaObject>("getNetworkInterfaces");
            string ethernet="";
            while(ifaces!=null&&ifaces.Call<bool>("hasMoreElements"))
            {
                using var nic=ifaces.Call<AndroidJavaObject>("nextElement");
                string name=nic.Call<string>("getName");
                if(!LocalNetworkName(name)||!nic.Call<bool>("isUp")||nic.Call<bool>("isLoopback"))continue;
                using var addresses=nic.Call<AndroidJavaObject>("getInetAddresses");
                while(addresses!=null&&addresses.Call<bool>("hasMoreElements"))
                {
                    using var addr=addresses.Call<AndroidJavaObject>("nextElement");
                    string value=addr.Call<string>("getHostAddress");
                    if(!IsLanAddress(value))continue;
                    if(!name.StartsWith("eth",StringComparison.OrdinalIgnoreCase))return value;
                    ethernet=value;
                }
            }
            if(ethernet.Length!=0)return ethernet;
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB34] Android LAN interface lookup: "+e.GetType().Name);}
#endif
        try{
            foreach(var nic in NetworkInterface.GetAllNetworkInterfaces()){
                if(nic.OperationalStatus!=OperationalStatus.Up||(!LocalNetworkName(nic.Name)&&nic.NetworkInterfaceType!=NetworkInterfaceType.Wireless80211&&nic.NetworkInterfaceType!=NetworkInterfaceType.Ethernet))continue;
                foreach(var unicast in nic.GetIPProperties().UnicastAddresses){var ip=unicast.Address;if(ip.AddressFamily==AddressFamily.InterNetwork&&IsLanAddress(ip.ToString()))return ip.ToString();}
            }
        }catch(Exception e){Debug.LogWarning("[OmniBonk OB34] managed LAN interface lookup: "+e.GetType().Name);}
        return "";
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
        if(!int.TryParse(configured,out port)||port<1||port>65535||port==27016){SetStatus("Choose a UDP game port other than 27016.");return;}
        PlayerPrefs.SetString(HostPortKey,port.ToString());PlayerPrefs.Save();
        internet=true;BeginRoom(new RoomPlan(true,"",port,HostSecret()),false);
    }
    private void StartPublicLookup()
    {
        StopPublicLookup();hostPublicAddress="";invite=null;publicAddressLookupFailed=false;
        // One explicit host action, one HTTPS public IPv4 check. No name, code, or game data is sent.
        try{publicLookup=UnityWebRequest.Get("https://api.ipify.org");publicLookup.timeout=6;publicLookup.redirectLimit=0;publicLookup.SendWebRequest();}
        catch(Exception){StopPublicLookup();publicAddressLookupFailed=true;SetStatus("Public IP unavailable; LAN still works.");}
    }
    private void StopPublicLookup()
    {
        if(publicLookup!=null){publicLookup.Dispose();publicLookup=null;}
    }
    private void PollPublicLookup()
    {
        if(publicLookup==null||!publicLookup.isDone)return;
        var response=publicLookup.result==UnityWebRequest.Result.Success?publicLookup.downloadHandler.text.Trim():"";
        StopPublicLookup();
        if(DirectInvite.IsPublicAddress(response,out var parsed)){
            SetPublicAddress(parsed.ToString());
            if(session!=null&&session.ConnectedPeers.Count==0)SetStatus("Forward UDP "+currentRoom.Port+" for internet play; LAN needs no forwarding.");
        }else {publicAddressLookupFailed=true;if(session!=null&&session.ConnectedPeers.Count==0)SetStatus("Public IP unavailable. Set manually if needed.");}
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
        // The same endpoint+secret code is valid over LAN; manual IP entry remains supported.
        GUIUtility.systemCopyBuffer=DirectInvite.Encode(hostLanAddress,currentRoom.Port,currentRoom.Secret);
    }
    private void PasteInvite()
    {
        try {
            string code=(GUIUtility.systemCopyBuffer??"").Trim();
            if(!DirectInvite.TryDecode(code,out _,out _,out _)&&!TryLanEndpoint(code)){SetStatus("Copy a complete invitation or local IP first.");return;}
            // Notify the native input listener; SetTextWithoutNotify left Join disabled.
            joinSecret.text=code;
        } catch(Exception){SetStatus("Clipboard unavailable. Paste into the join field.");}
    }
    private static bool TryLanEndpoint(string value)
    {
        var parts=value.Trim().Split(':');
        return parts.Length<=2&&IsLanAddress(parts[0])&&(parts.Length==1||int.TryParse(parts[1],out var port)&&port>0&&port<=65535&&port!=27016);
    }
    private void Join()
    {
        if(session!=null||pairing!=null)return;
        string input=joinSecret.text.Trim();
        if(DirectInvite.TryDecode(input,out var ip,out int port,out var key)){
            PlayerPrefs.SetString(GuestCodeKey,input);PlayerPrefs.Save();
            internet=!IsLanAddress(ip);BeginRoom(new RoomPlan(false,ip,port,key,IsLanAddress(ip)?ip:null),false);return;
        }
        if(TryLanEndpoint(input)){StartLanGuest(input);return;}
        SetStatus("Paste a complete invitation or enter the host's Wi-Fi IP.");
    }
    private void BeginRoom(RoomPlan room,bool retry)
    {
        currentRoom=room;localHost=room.Host;
        try
        {
            session=new DirectSession(room.Host,room.Secret,playerName()){RequireLobbyStart=true,MaxGuests=1};
            session.Failure+=OnFailure;
            if(room.Host){
                session.StartHost(room.Port,sharedExperience==null||sharedExperience());
                session.SetHostLobbyOptions(LocalOptionFlags());
                if(!string.IsNullOrEmpty(room.PairedLanAddress)&&!string.IsNullOrEmpty(room.PairedLanSecret))session.AuthorizeLanGuest(IPAddress.Parse(room.PairedLanAddress),room.PairedLanSecret);
                OpenLanHost(room);StartPublicLookup();
            }else{joinDeadline=Time.unscaledTime+(retry?8:20);session.Join(room.Address,room.Port);}
            ShowWaiting(room.Host);
            SetStatus(room.Host?"Waiting for your friend. Detecting internet address…":retry?"Waiting for host to return to lobby…":"Connecting to host…");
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
        if(!localHost||session==null||session.ConnectedPeers.Count!=0||currentRoom==null)return;
        var old=currentRoom;CancelSession();PlayerPrefs.DeleteKey(SecretKey);
        BeginRoom(new RoomPlan(true,"",old.Port,HostSecret()),false);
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
    private static void Rule(Transform parent,float y)=>MakeRule(parent,"Rule",y);
    private static GameObject MakeRule(Transform parent,string name,float y)
    {var r=RectChild(parent,name);Top(r,0,y,430,2);var img=r.gameObject.AddComponent<Image>();img.color=Ink("#5A4A34",.85f);img.raycastTarget=false;return r.gameObject;}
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

