import QtQuick
import Quickshell
Item { width: 28; height: 24
  Text { anchors.centerIn: parent; text: "♠"; font.pixelSize: 14; color: "#fff1e5" }
  MouseArea { anchors.fill: parent; onClicked: Quickshell.execDetached(["sh","-c","omarchy-bridge-tools"]) }
}
