#if UNITY_ANDROID && !UNITY_EDITOR
using System;
using System.Net;
using System.Net.Sockets;
using OmniBonk.Direct;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

// Native Unity screen for the future Android game-session adapter. Registration
// is explicit, so a connection-only build cannot advertise playable multiplayer.
internal sealed class OmniBonkAndroidLobby : MonoBehaviour
{
    private static Func<DirectSession,bool> enterGameLobby;
    private static Func<string> playerName;
    private static Func<bool> sharedExperience;
    private MainMenu menu;
    private DirectSession session;
    private GameObject canvasObject, safePanel, form, waiting;
    private Button opener;
    private TMP_InputField hostPort, joinAddress, joinSecret;
    private TextMeshProUGUI status, inviteText;
    private string invite;
    private bool shown;
    private float joinDeadline;
    private bool localHost;
    private Rect lastSafe;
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
        if (menu == null || enterGameLobby == null) { enabled = false; return; }
        canvasObject = new GameObject("OmniBonk Android lobby", typeof(RectTransform),typeof(Canvas),typeof(CanvasScaler),typeof(GraphicRaycaster));
        canvasObject.transform.SetParent(transform,false);
        var canvas = canvasObject.GetComponent<Canvas>();canvas.renderMode=RenderMode.ScreenSpaceOverlay;canvas.sortingOrder=410;
        var scaler=canvasObject.GetComponent<CanvasScaler>();scaler.uiScaleMode=CanvasScaler.ScaleMode.ScaleWithScreenSize;scaler.referenceResolution=new Vector2(1920,1080);scaler.matchWidthOrHeight=.5f;
        var safe = RectChild(canvasObject.transform,"Display safe area");
        RefreshSafeArea(safe);
        opener = MakeButton(safe,"OmniBonk", Show);
        var launchRect=(RectTransform)opener.transform;launchRect.anchorMin=launchRect.anchorMax=new Vector2(1f,1f);launchRect.pivot=new Vector2(1f,1f);
        launchRect.anchoredPosition=new Vector2(-32,-32);launchRect.sizeDelta=new Vector2(290,78);
        safePanel = new GameObject("Direct lobby screen",typeof(RectTransform),typeof(Image));safePanel.transform.SetParent(safe,false);Stretch((RectTransform)safePanel.transform);
        safePanel.GetComponent<Image>().color=new Color(.025f,.055f,.065f,.97f);
        var card=RectChild(safePanel.transform,"Lobby content");card.anchorMin=new Vector2(.16f,.12f);card.anchorMax=new Vector2(.84f,.88f);card.offsetMin=card.offsetMax=Vector2.zero;
        var stack=card.gameObject.AddComponent<VerticalLayoutGroup>();stack.childAlignment=TextAnchor.MiddleCenter;stack.spacing=14;stack.childControlWidth=stack.childControlHeight=true;stack.childForceExpandWidth=true;stack.childForceExpandHeight=false;
        AddLabel(card,"OmniBonk",50,74);
        form = RectChild(card,"Connection options").gameObject;var formStack=form.AddComponent<VerticalLayoutGroup>();formStack.spacing=12;formStack.childAlignment=TextAnchor.MiddleCenter;formStack.childForceExpandWidth=true;formStack.childForceExpandHeight=false; formStack.childControlWidth=formStack.childControlHeight=true;
        var hostRow=RectChild(form.transform,"Host row");var rowLayout=hostRow.gameObject.AddComponent<HorizontalLayoutGroup>();rowLayout.spacing=12;rowLayout.childControlWidth=rowLayout.childControlHeight=true;rowLayout.childForceExpandWidth=true;rowLayout.childForceExpandHeight=true;Height(hostRow.gameObject,64);
        hostPort=MakeInput(hostRow,"Port (UDP)","27015",5);hostPort.contentType=TMP_InputField.ContentType.IntegerNumber;
        MakeButton(hostRow,"Host",Host);
        AddLabel(form.transform,"Or join a friend",28,45);
        joinAddress=MakeInput(form.transform,"Host IP:port","",64);
        joinSecret=MakeInput(form.transform,"Private invite","",64);joinSecret.contentType=TMP_InputField.ContentType.Password;
        var join=MakeButton(form.transform,"Join",Join);Height(join.gameObject,68);
        waiting=RectChild(card,"Connection status").gameObject;var waitStack=waiting.AddComponent<VerticalLayoutGroup>();waitStack.spacing=14;waitStack.childControlWidth=waitStack.childControlHeight=true;waitStack.childForceExpandWidth=true;waitStack.childForceExpandHeight=false;
        inviteText=AddLabel(waiting.transform,"",28,100);inviteText.enableWordWrapping=true;
        var copy=MakeButton(waiting.transform,"Copy private invite",CopyInvite);Height(copy.gameObject,65);copy.gameObject.SetActive(false);
        copyButton=copy;
        waiting.SetActive(false);
        status=AddLabel(card,"",27,70);status.enableWordWrapping=true;
        var back=MakeButton(card,"Back",CancelAndHide);Height(back.gameObject,64);
        safePanel.SetActive(false);
    }
    private Button copyButton;

    private void Update()
    {
        if (canvasObject == null || menu == null) return;
        var safe = (RectTransform)canvasObject.transform.GetChild(0);
        if (lastSafe != Screen.safeArea || lastWidth != Screen.width || lastHeight != Screen.height) RefreshSafeArea(safe);
        bool atMain = SaveManager.loaded && SaveManager.Instance?.config?.otherSettings != null && SaveManager.Instance.config.otherSettings.hasAcceptedPhotoSensitivity && menu.tabMenu != null && menu.tabMenu.activeInHierarchy &&
            (menu.settings == null || !menu.settings.activeInHierarchy) && (menu.credits == null || !menu.credits.activeInHierarchy) &&
            (menu.GetComponent<AndroidModsMenu>()?.IsOpen != true);
        if (!atMain && shown) { CancelAndHide(); return; }
        opener.gameObject.SetActive(atMain&&!shown);
        if (!shown) return;
        if (MyInputManager.GetButtonDown(MyInputManager.UIAbort) && (joinAddress == null || !joinAddress.isFocused) && (joinSecret == null || !joinSecret.isFocused) && (hostPort == null || !hostPort.isFocused)) { CancelAndHide(); return; }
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

    private void Show(){shown=true;safePanel.SetActive(true);opener.gameObject.SetActive(false);ShowForm();SetStatus("");}
    private void Hide(){shown=false;safePanel.SetActive(false);opener.gameObject.SetActive(true);invite=null;inviteText.text="";joinSecret.text="";EventSystem.current?.SetSelectedGameObject(opener.gameObject);}
    private void CancelAndHide(){CancelSession();Hide();}
    private void CancelSession(){var current=session;session=null;if(current!=null)current.Dispose();invite=null;}
    private void ShowForm(){waiting.SetActive(false);form.SetActive(true);}
    private void ShowWaiting(bool host){form.SetActive(false);waiting.SetActive(true);copyButton.gameObject.SetActive(host);inviteText.text=host?"Share your reachable IP and port with your friend, plus this private invite.":"Connecting…";}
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
    private void OnDestroy(){CancelSession();if(canvasObject!=null)Destroy(canvasObject);}

    private void RefreshSafeArea(RectTransform safe)
    {
        lastSafe=Screen.safeArea;lastWidth=Screen.width;lastHeight=Screen.height;
        safe.anchorMin=new Vector2(lastSafe.xMin/Mathf.Max(1,lastWidth),lastSafe.yMin/Mathf.Max(1,lastHeight));safe.anchorMax=new Vector2(lastSafe.xMax/Mathf.Max(1,lastWidth),lastSafe.yMax/Mathf.Max(1,lastHeight));safe.offsetMin=safe.offsetMax=Vector2.zero;
    }
    private static RectTransform RectChild(Transform parent,string name){var rect=new GameObject(name,typeof(RectTransform)).GetComponent<RectTransform>();rect.SetParent(parent,false);return rect;}
    private static void Stretch(RectTransform rect){rect.anchorMin=Vector2.zero;rect.anchorMax=Vector2.one;rect.offsetMin=rect.offsetMax=Vector2.zero;}
    private static void Height(GameObject go,float height){var layout=go.GetComponent<LayoutElement>()??go.AddComponent<LayoutElement>();layout.preferredHeight=height;layout.minHeight=height;}
    private static TextMeshProUGUI AddLabel(Transform parent,string text,float size,float height)
    {
        var rect=RectChild(parent,"Label");var label=rect.gameObject.AddComponent<TextMeshProUGUI>();label.font=TMP_Settings.defaultFontAsset;label.text=text;label.fontSize=size;label.alignment=TextAlignmentOptions.Center;label.color=new Color(.95f,.95f,.86f);label.raycastTarget=false;Height(rect.gameObject,height);return label;
    }
    private static Button MakeButton(Transform parent,string text,UnityEngine.Events.UnityAction click)
    {
        var rect=RectChild(parent,text);var image=rect.gameObject.AddComponent<Image>();image.color=new Color(.18f,.28f,.27f,1f);var b=rect.gameObject.AddComponent<Button>();b.targetGraphic=image;b.onClick.AddListener(click);var label=AddLabel(rect,text,32,1);Stretch(label.rectTransform);label.enableAutoSizing=true;label.fontSizeMin=18;label.fontSizeMax=32;return b;
    }
    private static TMP_InputField MakeInput(Transform parent,string hint,string value,int limit)
    {
        var rect=RectChild(parent,hint);var bg=rect.gameObject.AddComponent<Image>();bg.color=new Color(.12f,.18f,.19f,1f);Height(rect.gameObject,64);
        var area=RectChild(rect,"Text area");Stretch(area);area.offsetMin=new Vector2(14,6);area.offsetMax=new Vector2(-14,-6);area.gameObject.AddComponent<RectMask2D>();
        var placeholder=AddLabel(area,hint,26,1);Stretch(placeholder.rectTransform);placeholder.alignment=TextAlignmentOptions.MidlineLeft;placeholder.color=new Color(.6f,.68f,.67f);
        var label=AddLabel(area,"",29,1);Stretch(label.rectTransform);label.alignment=TextAlignmentOptions.MidlineLeft;label.enableWordWrapping=false;
        var field=rect.gameObject.AddComponent<TMP_InputField>();field.targetGraphic=bg;field.textViewport=area;field.textComponent=label;field.placeholder=placeholder;field.lineType=TMP_InputField.LineType.SingleLine;field.characterLimit=limit;field.text=value;return field;
    }
}
#endif
