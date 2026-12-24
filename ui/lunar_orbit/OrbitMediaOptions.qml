import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

Item {
    id: panel

    required property var config
    required property var search

    property bool reducedMotion: false
    property bool advanced: false
    readonly property var analysis: search.analysis

    implicitHeight: settingsColumn.implicitHeight + 32

    Rectangle {
        anchors.fill: parent
        radius: 16
        color: "#19191D"
        border.color: "#2B2B31"
    }

    FolderDialog {
        id: destinationDialog
        title: "Папка сохранения"

        onAccepted:
            panel.config.setDestinationUrl(selectedFolder)
    }

    ColumnLayout {
        id: settingsColumn

        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 16

        spacing: 12

        RowLayout {
            Layout.fillWidth: true

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4

                Text {
                    text: "Параметры материала"
                    color: "#FFDF00"
                    font.pixelSize: 12
                }

                Text {
                    Layout.fillWidth: true

                    text: panel.search.selected.title || ""
                    textFormat: Text.PlainText
                    color: "#F4F4F6"
                    font.pixelSize: 15
                    font.weight: Font.Medium
                    elide: Text.ElideRight
                }
            }

            OrbitActionButton {
                text: "Закрыть"
                reducedMotion: panel.reducedMotion

                onClicked:
                    panel.search.closeSelection()
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6

            RowLayout {
                Layout.fillWidth: true

                BusyIndicator {
                    Layout.preferredWidth: 24
                    Layout.preferredHeight: 24
                    running: panel.analysis.busy
                    visible: running
                }

                Text {
                    Layout.fillWidth: true
                    color: "#B8B8C0"
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                    textFormat: Text.PlainText

                    text: {
                        if (panel.analysis.busy)
                            return "Анализ медиапотоков..."

                        if (panel.analysis.state === "error")
                            return panel.analysis.error

                        if (panel.analysis.state === "cancelled")
                            return "Анализ отменён."

                        if (!panel.analysis.ready)
                            return "Ожидание анализа источника."

                        const s = panel.analysis.summary
                        const video = s.videoAvailable
                            ? (s.maximumHeight > 0
                                ? s.maximumHeight + "p"
                                : "разрешение неизвестно")
                            : "нет видео"

                        const audio = s.audioAvailable
                            ? (s.maximumAudioBitrate > 0
                                ? Math.round(s.maximumAudioBitrate)
                                    + " kbps"
                                : "битрейт неизвестен")
                            : "нет аудио"

                        return "Источник: " + video
                            + " · аудио: " + audio
                            + " · потоков: " + s.streamCount
                    }
                }

                OrbitActionButton {
                    visible: panel.analysis.busy
                    text: "Отмена"
                    reducedMotion: panel.reducedMotion
                    onClicked: panel.analysis.cancel()
                }

                OrbitActionButton {
                    visible: panel.analysis.state === "error"
                        || panel.analysis.state === "cancelled"
                    text: "Повторить"
                    reducedMotion: panel.reducedMotion
                    onClicked: panel.analysis.retry()
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            OrbitActionButton {
                Layout.fillWidth: true
                text: "Аудио"

                enabled: !panel.analysis.ready
                    || panel.config.audioAvailable
                primary: panel.config.mode === "audio"
                reducedMotion: panel.reducedMotion

                onClicked:
                    panel.config.setMode("audio")
            }

            OrbitActionButton {
                Layout.fillWidth: true
                text: "Видео"

                enabled: !panel.analysis.ready
                    || panel.config.videoAvailable
                primary: panel.config.mode === "video"
                reducedMotion: panel.reducedMotion

                onClicked:
                    panel.config.setMode("video")
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                spacing: 5

                Text {
                    text: "Формат"
                    color: "#B8B8C0"
                    font.pixelSize: 12
                }

                OrbitChoice {
                    objectName: "mediaFormatChoice"

                    Layout.fillWidth: true
                    reducedMotion: panel.reducedMotion

                    model: panel.config.formats

                    currentIndex:
                        panel.config.formats.indexOf(
                            panel.config.format
                        )

                    onActivated:
                        panel.config.setFormat(currentText)
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 2
                spacing: 5

                Text {
                    text: "Качество"
                    color: "#B8B8C0"
                    font.pixelSize: 12
                }

                OrbitChoice {
                    objectName: "mediaQualityChoice"

                    Layout.fillWidth: true
                    reducedMotion: panel.reducedMotion

                    enabled: panel.config.availableQualities.length > 0

                    model: panel.config.availableQualities

                    currentIndex:
                        panel.config.availableQualities.indexOf(
                            panel.config.effectiveQuality
                        )

                    onActivated:
                        panel.config.setQuality(currentText)
                }
            }
        }

        Text {
            Layout.fillWidth: true

            text: panel.config.qualityHint
                + (panel.config.effectiveQuality.length > 0
                    && panel.config.effectiveQuality !== panel.config.quality
                    ? "\\nПредпочтение: " + panel.config.quality
                        + ". Для источника: "
                        + panel.config.effectiveQuality
                    : "")
            color: "#9999A2"
            font.pixelSize: 11
            wrapMode: Text.WordWrap
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Text {
                Layout.fillWidth: true

                text: panel.config.destination
                    || "Папка не выбрана"

                textFormat: Text.PlainText
                color: "#B8B8C0"
                font.pixelSize: 13
                elide: Text.ElideMiddle
            }

            OrbitActionButton {
                text: "Выбрать папку"
                reducedMotion: panel.reducedMotion

                onClicked:
                    destinationDialog.open()
            }
        }

        Text {
            Layout.fillWidth: true

            visible: panel.config.error.length > 0
            text: panel.config.error
            color: "#E5A19A"
            font.pixelSize: 12
            wrapMode: Text.WordWrap
        }

        OrbitActionButton {
            Layout.fillWidth: true

            text: panel.advanced
                ? "Скрыть дополнительные параметры"
                : "Дополнительные параметры"

            reducedMotion: panel.reducedMotion

            onClicked:
                panel.advanced = !panel.advanced
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.advanced
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                visible: panel.config.mode === "audio"

                Text {
                    Layout.fillWidth: true

                    text: "Частота дискретизации"
                    color: "#B8B8C0"
                    font.pixelSize: 12
                }

                OrbitChoice {
                    Layout.preferredWidth: 145

                    reducedMotion: panel.reducedMotion

                    model: panel.config.sampleRates

                    currentIndex:
                        panel.config.sampleRates.indexOf(
                            panel.config.sampleRate
                        )

                    onActivated:
                        panel.config.setSampleRate(currentText)
                }
            }

            CheckBox {
                text: "Сохранять метаданные"
                checked: panel.config.metadata

                onToggled:
                    panel.config.setMetadata(checked)
            }

        }

        Text {
            Layout.fillWidth: true
            text: "YouTube · Только материалы, загрузка которых разрешена правообладателем и сервисом."
            color: "#B8B8C2"
            font.pixelSize: 12
            wrapMode: Text.WordWrap
        }

        CheckBox {
            id: permission
            Layout.fillWidth: true
            text: "Подтверждаю разрешение на загрузку"
        }
        OrbitActionButton {
            Layout.fillWidth: true
            text: "Скачать"
            enabled: permission.checked && panel.config.sourceReady && !!panel.config.destination && !!panel.config.effectiveQuality
            onClicked: {
                operations.downloadYouTube(panel.config, panel.search.selected, permission.checked)
                permission.checked = false
            }
        }
        FileDialog {
            id: studioFile
            title: "Выберите собственный видеофайл"
            nameFilters: ["Видео (*.mp4 *.webm *.mkv *.mov)"]
            onAccepted: operations.importStudio(selectedFile, panel.config, panel.search.selected)
        }

        OrbitActionButton {
            Layout.fillWidth: true
            text: "Обработать свой файл"
            enabled: panel.config.sourceReady && !!panel.config.destination
                     && !!panel.config.effectiveQuality
            onClicked: studioFile.open()
        }

        Text {
            Layout.fillWidth: true
            text: operations.notice || (!panel.config.destination ? "Выберите папку назначения"
                  : !panel.config.sourceReady ? "Нужен успешный анализ ролика"
                  : !panel.config.effectiveQuality ? "Выбранный поток недоступен"
                  : "Качество ограничено исходным файлом")
            color: "#C9B6FF"
            font.pixelSize: 12
            wrapMode: Text.WordWrap
        }
    }
}
