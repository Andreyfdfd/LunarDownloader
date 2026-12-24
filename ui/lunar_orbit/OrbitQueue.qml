import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

ColumnLayout {
    id: pane
    required property bool history
    spacing: 10
    FolderDialog {
        id: folder
        onAccepted: localConfig.setDestinationUrl(selectedFolder)
    }
    FileDialog {
        id: file
        onAccepted: operations.add(selectedFile, localConfig)
    }
    RowLayout {
        visible: !pane.history
        ComboBox {
            model: ["Аудио", "Видео"]
            onActivated: localConfig.setMode(currentIndex ? "video" : "audio")
        }
        ComboBox {
            model: localConfig.formats
            currentIndex: localConfig.formats.indexOf(localConfig.format)
            onActivated: localConfig.setFormat(currentText)
        }
        ComboBox {
            Layout.fillWidth: true
            model: localConfig.qualities
            currentIndex: localConfig.qualities.indexOf(localConfig.quality)
            onActivated: localConfig.setQuality(currentText)
        }
    }
    RowLayout {
        visible: !pane.history
        Button { text: "Папка"; onClicked: folder.open() }
        Label {
            Layout.fillWidth: true
            text: localConfig.destination || "Выберите папку результата"
            elide: Text.ElideLeft
            color: "#DADAE0"
        }
        OrbitActionButton {
            text: "Добавить файл"
            primary: true
            enabled: !!localConfig.destination
            onClicked: file.open()
        }
    }
    RowLayout {
        visible: !pane.history
        Label { text: "Параллельно"; color: "#DADAE0" }
        SpinBox {
            from: 1
            to: 4
            value: operations.parallel
            onValueModified: operations.configure(value)
        }
        Button {
            text: operations.paused ? "Продолжить запуск" : "Отложить запуск"
            onClicked: operations.toggle()
        }
        Button { text: "Отменить все"; onClicked: operations.cancel(-1) }
    }
    Label {
        Layout.fillWidth: true
        text: localConfig.error || operations.notice
        color: "#C9B6FF"
        wrapMode: Text.Wrap
    }
    ListView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        model: operations.rows
        ScrollBar.vertical: ScrollBar {}
        delegate: RowLayout {
            required property var modelData
            width: ListView.view.width - 14
            readonly property bool done: ["Completed", "Failed", "Interrupted", "Cancelled"].includes(modelData.state)
            visible: pane.history === done
            height: visible ? 64 : 0
            ColumnLayout {
                Layout.fillWidth: true
                Label {
                    Layout.fillWidth: true
                    color: "#F4F4F6"
                    text: modelData.name
                    elide: Text.ElideMiddle
                }
                Label {
                    Layout.fillWidth: true
                    color: "#B7B7C7"
                    text: ({"Queued":"В очереди", "Resolving":"Подготовка", "Processing":"Обработка",
                            "Validating":"Проверка", "Completed":"Готово", "Cancelling":"Отмена",
                            "Cancelled":"Отменено", "Failed":"Ошибка", "Interrupted":"Прервано"}[modelData.state]
                            || modelData.state) + "  " + modelData.detail
                    elide: Text.ElideRight
                    ToolTip.visible: mouse.containsMouse
                    ToolTip.text: text
                    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                }
            }
            Button {
                visible: modelData.state !== "Completed"
                enabled: modelData.state !== "Cancelling"
                text: parent.done ? "Повторить" : "Отменить"
                onClicked: parent.done ? operations.retry(modelData.index) : operations.cancel(modelData.index)
            }
        }
    }
}
