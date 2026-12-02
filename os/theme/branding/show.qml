/* Tenketsu OS installer slideshow (Calamares) */
import QtQuick 2.0;
import calamares.slideshow 1.0;
Presentation {
    id: presentation
    Timer { interval: 7000; running: presentation.activatedInCalamares; repeat: true; onTriggered: presentation.goToNextSlide() }
    function slide(t, s) { return t }
    Slide { Rectangle { anchors.fill: parent; color: "#0c0c0f" }
        Text { anchors.centerIn: parent; width: parent.width * 0.8; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; color: "#ededee"; font.pixelSize: 22
               text: "Welcome to <b>Tenketsu OS</b><br><br><font color='#a1a1aa' size='4'>Your own desktop, your own search engine, and an AI that works for you.</font>" } }
    Slide { Rectangle { anchors.fill: parent; color: "#0c0c0f" }
        Text { anchors.centerIn: parent; width: parent.width * 0.8; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; color: "#ededee"; font.pixelSize: 22
               text: "🔒 <b>Private by design</b><br><br><font color='#a1a1aa' size='4'>No telemetry. Encrypted DNS. If you chose disk encryption, only your password can unlock it. Nobody else has a key, not even us.</font>" } }
    Slide { Rectangle { anchors.fill: parent; color: "#0c0c0f" }
        Text { anchors.centerIn: parent; width: parent.width * 0.8; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; color: "#ededee"; font.pixelSize: 22
               text: "🛍 <b>Thousands of apps</b><br><br><font color='#a1a1aa' size='4'>Our Store, Flathub, Snap, the AUR, and even many Windows apps.</font>" } }
    Slide { Rectangle { anchors.fill: parent; color: "#0c0c0f" }
        Text { anchors.centerIn: parent; width: parent.width * 0.8; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; color: "#ededee"; font.pixelSize: 22
               text: "⌨ <b>Press Super</b> for everything<br><br><font color='#a1a1aa' size='4'>Apps, web search and Tenketsu One in one bar. Open Help any time.</font>" } }
}
