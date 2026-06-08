import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

ApplicationWindow {
    id: root
    width: 1400
    height: 800
    minimumWidth: 1000
    minimumHeight: 600
    title: "MemoryNote3 - 通用记忆笔记本"
    visible: true

    // 状态
    property bool isLoading: false
    property int currentPage: 1
    property int pageSize: 50
    property int totalCount: 0
    property string currentTypeFilter: ""
    property string currentTagFilter: ""
    property string currentSourceFilter: ""
    property string currentSearch: ""
    property string selectedMemoryId: ""
    property var selectedMemory: null
    property var sourceConstants: ({})
    property string lastDecisionId: ""
    
    // 来源图标映射
    function sourceIcon(source) {
        if (source === "reference" || source === "game_database") return "📚"
        if (source === "personal") return "✏️"
        if (source === "derived_rule") return "⚙️"
        return "📄"
    }
    
    // 是否可编辑
    function canEdit(source) {
        return source === "personal" || source === "derived_rule"
    }
    
    // 是否可删除
    function canDelete(source) {
        return source === "personal" || source === "derived_rule"
    }

    // 加载遮罩
    Rectangle {
        id: loadingOverlay
        anchors.fill: parent
        color: "#F0F0F0"
        visible: isLoading
        z: 100

        Column {
            anchors.centerIn: parent
            spacing: 16

            BusyIndicator {
                width: 48
                height: 48
                anchors.horizontalCenter: parent.horizontalCenter
                running: true
            }

            Text {
                text: "加载数据中..."
                font.pixelSize: 16
                anchors.horizontalCenter: parent.horizontalCenter
            }
        }
    }

    // 主布局
    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // 顶部工具栏
        RowLayout {
            id: toolbar
            Layout.fillWidth: true
            Layout.margins: 10
            spacing: 8

            Button {
                text: "新建"
                onClicked: createDialog.open()
            }

            Button {
                text: "导入"
                onClicked: importDialog.open()
            }

            Button {
                text: "保存"
                onClicked: bridge.forceSave()
            }

            Button {
                text: "决策"
                onClicked: decideDialog.open()
                ToolTip.visible: hovered
                ToolTip.text: "打开决策面板"
            }

            Button {
                text: "归纳规则"
                onClicked: {
                    var count = bridge.triggerRuleInduction()
                    statusText.text = "归纳出 " + count + " 条规则"
                }
            }

            Item { Layout.fillWidth: true }

            Text {
                id: statusText
                text: "准备就绪"
                verticalAlignment: Text.AlignVCenter
            }

            Text {
                text: " | 总计: " + totalCount + " 条"
                verticalAlignment: Text.AlignVCenter
            }

            Text {
                text: "来源:"
                verticalAlignment: Text.AlignVCenter
            }

            ComboBox {
                id: sourceBox
                width: 150
                model: ["全部", "📚 参考库", "✏️ 个人经验", "⚙️ 派生规则"]
                onActivated: {
                    var sources = ["", "reference", "personal", "derived_rule"]
                    currentSourceFilter = sources[currentIndex]
                    currentPage = 1
                    loadMemories()
                }
            }

            Text {
                text: "类型:"
                verticalAlignment: Text.AlignVCenter
            }

            ComboBox {
                id: typeBox
                width: 180
                model: ["全部"]
                property bool initialized: false
                onActivated: {
                    currentTypeFilter = (currentIndex > 0) ? currentText : ""
                    currentPage = 1
                    loadMemories()
                }
            }

            Text {
                text: "标签:"
                verticalAlignment: Text.AlignVCenter
            }

            ComboBox {
                id: tagBox
                width: 150
                model: ["全部"]
                onActivated: {
                    currentTagFilter = (currentIndex > 0) ? currentText : ""
                    currentPage = 1
                    loadMemories()
                }
            }

            TextField {
                id: searchField
                width: 250
                placeholderText: "搜索..."
                onTextChanged: debounceTimer.restart()
            }

            Button {
                text: "搜索"
                onClicked: {
                    currentPage = 1
                    currentSearch = searchField.text
                    loadMemories()
                }
            }
        }

        // 搜索防抖定时器
        Timer {
            id: debounceTimer
            interval: 300
            onTriggered: {
                currentPage = 1
                currentSearch = searchField.text
                loadMemories()
            }
        }

        // 主内容区
        SplitView {
            id: mainSplit
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 10
            orientation: Qt.Horizontal

            // 列表视图
            Rectangle {
                SplitView.fillWidth: true
                color: "#FAFAFA"
                border.color: "#DDD"
                border.width: 1

                ListView {
                    id: memoryList
                    anchors.fill: parent
                    anchors.margins: 5
                    clip: true
                    cacheBuffer: 400

                    model: ListModel { id: listModel }

                    delegate: Rectangle {
                        id: memoryDelegate
                        width: memoryList.width - 10
                        height: 75
                        color: ListView.isCurrentItem ? "#E3F2FD" : "#FFFFFF"
                        border.color: "#DDD"
                        radius: 4
                        
                        // 缓存 item 数据，避免嵌套组件中的 model 冲突
                        property string memTags: tags || ""
                        property string memDesc: description || "(无内容)"
                        property string memSource: source || "personal"
                        property string memType: type || ""
                        property string memTimestamp: timestamp ? timestamp.substring(0, 19).replace('T', ' ') : ""
                        
                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                memoryList.currentIndex = index
                                selectedMemoryId = model.id
                                loadDetail(model.id)
                            }
                        }

                        Row {
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 8

                            // 来源图标
                            Text {
                                text: sourceIcon(memSource)
                                font.pixelSize: 20
                                verticalAlignment: Text.AlignVCenter
                            }

                            Column {
                                width: parent.width - 40
                                spacing: 2

                                Row {
                                    spacing: 8
                                    Text {
                                        text: memType
                                        color: "#1976D2"
                                        font.bold: true
                                        font.pixelSize: 12
                                    }
                                    Text {
                                        text: memTimestamp
                                        color: "#999"
                                        font.pixelSize: 11
                                    }
                                    Rectangle {
                                        width: sourceLabel.width + 8
                                        height: 16
                                        radius: 3
                                        color: (memSource === "reference" || memSource === "game_database") ? "#E8F5E9" :
                                               memSource === "personal" ? "#FFF3E0" : "#F3E5F5"
                                        
                                        Text {
                                            id: sourceLabel
                                            text: memSource
                                            font.pixelSize: 10
                                            color: "#666"
                                            anchors.centerIn: parent
                                        }
                                    }
                                }

                                Text {
                                    text: memDesc
                                    color: "#333"
                                    font.pixelSize: 13
                                    elide: Text.ElideRight
                                    width: parent.width
                                    maximumLineCount: 2
                                }

                                Row {
                                    spacing: 4
                                    Repeater {
                                        model: memTags.split(",").filter(function(s){ return s.length > 0 && index < 5; })
                                        delegate: Text {
                                            text: "#" + modelData
                                            color: "#2E7D32"
                                            font.pixelSize: 11
                                            visible: index < 5
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // 详情面板
            Rectangle {
                width: 450
                color: "white"
                border.color: "#DDD"

                Column {
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 8

                    Row {
                        spacing: 8
                        Text {
                            text: "记忆详情"
                            font.bold: true
                            font.pixelSize: 16
                        }
                        Text {
                            text: selectedMemory ? sourceIcon(selectedMemory.source) : ""
                            font.pixelSize: 18
                        }
                    }

                    Text {
                        text: "来源: " + (selectedMemory ? selectedMemory.source : "-")
                        color: "#666"
                        font.pixelSize: 11
                    }

                    Text {
                        text: "类型:"
                        color: "#666"
                        font.pixelSize: 11
                    }
                    TextField {
                        id: detailType
                        width: parent.width - 24
                        placeholderText: "类型"
                        enabled: selectedMemory ? canEdit(selectedMemory.source) : false
                    }

                    Text {
                        text: "内容:"
                        color: "#666"
                        font.pixelSize: 11
                    }
                    TextArea {
                        id: detailContent
                        width: parent.width - 24
                        height: 180
                        placeholderText: "记忆内容"
                        wrapMode: TextArea.Wrap
                        enabled: selectedMemory ? canEdit(selectedMemory.source) : false
                    }

                    Text {
                        text: "标签(逗号分隔):"
                        color: "#666"
                        font.pixelSize: 11
                    }
                    TextField {
                        id: detailTags
                        width: parent.width - 24
                        placeholderText: "标签1, 标签2"
                        enabled: selectedMemory ? canEdit(selectedMemory.source) : false
                    }

                    Text {
                        text: "ID: " + (selectedMemoryId || "(未选择)")
                        color: "#999"
                        font.pixelSize: 10
                        elide: Text.ElideRight
                        width: parent.width - 24
                    }

                    Item { height: 10 }

                    Row {
                        spacing: 8
                        Button {
                            text: "保存修改"
                            enabled: selectedMemory ? canEdit(selectedMemory.source) : false
                            onClicked: saveMemory()
                        }
                        Button {
                            text: "删除"
                            enabled: selectedMemory ? canDelete(selectedMemory.source) : false
                            onClicked: deleteDialog.open()
                        }
                    }

                    Item { Layout.fillHeight: true }
                }
            }
        }

        // 分页栏
        Row {
            id: pageBar
            Layout.fillWidth: true
            Layout.margins: 10
            spacing: 16
            height: 40

            Button {
                text: "上一页"
                enabled: currentPage > 1
                onClicked: {
                    currentPage--
                    loadMemories()
                }
            }

            Text {
                text: "第 " + currentPage + " 页"
                verticalAlignment: Text.AlignVCenter
            }

            Button {
                text: "下一页"
                enabled: (currentPage * pageSize) < totalCount
                onClicked: {
                    currentPage++
                    loadMemories()
                }
            }
        }
    }

    // 新建记忆对话框
    Dialog {
        id: createDialog
        title: "新建记忆"
        standardButtons: Dialog.Ok | Dialog.Cancel
        modal: true
        implicitWidth: 500

        Column {
            spacing: 8
            width: parent.width

            Text { text: "来源:" }
            ComboBox {
                id: newSource
                width: parent.width
                model: ["✏️ 个人经验 (personal)", "⚙️ 派生规则 (derived_rule)", "📚 参考库 (reference)"]
                property var sourceValues: ["personal", "derived_rule", "reference"]
            }

            Text { text: "类型:" }
            TextField {
                id: newType
                width: parent.width
                placeholderText: "类型 (可选)"
            }

            Text { text: "内容:" }
            TextArea {
                id: newContent
                width: parent.width
                height: 150
                placeholderText: "记忆内容..."
                wrapMode: TextArea.Wrap
            }

            Text { text: "标签(逗号分隔):" }
            TextField {
                id: newTags
                width: parent.width
                placeholderText: "标签1, 标签2"
            }
        }

        onAccepted: {
            var tags = []
            if (newTags.text.length > 0) {
                var parts = newTags.text.split(",")
                for (var i = 0; i < parts.length; i++) {
                    var t = parts[i].trim()
                    if (t.length > 0) tags.push(t)
                }
            }
            var source = newSource.sourceValues[newSource.currentIndex]
            bridge.createMemory(newContent.text, newType.text, source, tags)
            newType.text = ""
            newContent.text = ""
            newTags.text = ""
            currentPage = 1
            loadMemories()
        }
    }

    // 导入对话框
    Dialog {
        id: importDialog
        title: "批量导入"
        standardButtons: Dialog.Ok | Dialog.Cancel
        modal: true
        implicitWidth: 600
        implicitHeight: 400

        Column {
            spacing: 8
            width: parent.width

            Text { text: "导入格式:" }
            ComboBox {
                id: importFormat
                width: parent.width
                model: ["JSON", "CSV"]
            }

            Text { text: "来源:" }
            ComboBox {
                id: importSource
                width: parent.width
                model: ["✏️ 个人经验", "📚 参考库", "⚙️ 派生规则"]
                property var sourceValues: ["personal", "reference", "derived_rule"]
            }

            Text { text: "数据 (JSON数组 或 CSV格式):" }
            TextArea {
                id: importData
                width: parent.width
                height: 200
                placeholderText: 'JSON: [{"type":"xxx","content":{"description":"xxx"},"tags":["tag1"]}]'
                wrapMode: TextArea.Wrap
            }

            CheckBox {
                id: skipDupCheck
                text: "跳过重复内容"
                checked: true
            }
        }

        onAccepted: {
            var source = importSource.sourceValues[importSource.currentIndex]
            var result
            
            if (importFormat.currentIndex === 0) {
                result = JSON.parse(bridge.importFromJson(importData.text, source, skipDupCheck.checked))
            } else {
                result = JSON.parse(bridge.importFromCsv(importData.text, source, skipDupCheck.checked))
            }
            
            statusText.text = "导入完成: 成功 " + result.success + " 条, 跳过 " + result.skipped + " 条"
            importData.text = ""
            loadMemories()
        }
    }

    // 决策对话框
    Dialog {
        id: decideDialog
        title: "决策面板"
        standardButtons: Dialog.Close
        modal: true
        implicitWidth: 500

        Column {
            spacing: 8
            width: parent.width

            Text { text: "当前状态 (JSON格式):" }
            TextArea {
                id: decideState
                width: parent.width
                height: 100
                text: '{"status": "429", "candidates": [{"label": "retry_with_backoff", "score": 80}, {"label": "fail_fast", "score": 20}]}'
                wrapMode: TextArea.Wrap
            }

            Button {
                text: "获取推荐"
                onClicked: {
                    var result = JSON.parse(bridge.decide(decideState.text))
                    var altText = ""
                    if (result.alternatives && result.alternatives.length > 0) {
                        altText = "\n备选: " + result.alternatives.map(function(a) {
                            return a.action + (a.score !== undefined ? "(" + a.score + ")" : "")
                        }).join(", ")
                    }
                    decideResult.text = "推荐: " + (result.action_label || result.action) +
                        "\n规则: " + (result.rule || "-") +
                        "\n置信度: " + ((result.confidence || 0) * 100).toFixed(0) + "%" +
                        "\n原因: " + (result.reason || "-") +
                        "\n决策ID: " + (result.decision_id || "-") + altText
                    lastDecisionId = result.decision_id || ""
                }
            }

            Text { text: "结果:" }
            Text {
                id: decideResult
                width: parent.width
                wrapMode: Text.Wrap
            }

            Row {
                spacing: 8
                Text { text: "实际结果:" }
                ComboBox {
                    id: feedbackResult
                    width: 100
                    model: ["win", "lose", "draw"]
                }
                Text { text: "评分:" }
                TextField {
                    id: feedbackScore
                    width: 50
                    placeholderText: "A"
                }
                Button {
                    text: "提交反馈"
                    onClicked: {
                        if (lastDecisionId) {
                            bridge.feedback(lastDecisionId, feedbackResult.currentText, feedbackScore.text)
                            statusText.text = "反馈已记录"
                        }
                    }
                }
            }
        }
    }

    // 删除确认对话框
    Dialog {
        id: deleteDialog
        title: "确认删除"
        standardButtons: Dialog.Yes | Dialog.No
        modal: true
        
        Text {
            text: "确定要删除这条记忆吗？\n此操作不可撤销。"
        }
        
        onAccepted: {
            var result = bridge.deleteMemory(selectedMemoryId)
            if (result === "success") {
                selectedMemoryId = ""
                selectedMemory = null
                detailContent.text = ""
                detailType.text = ""
                detailTags.text = ""
                loadMemories()
            } else {
                statusText.text = result
            }
        }
    }

    // 功能函数
    function loadMemories() {
        var memoriesJson = bridge.searchMemories(
            currentSearch, currentTypeFilter, currentTagFilter,
            currentSourceFilter, "", "", currentPage, pageSize
        )
        var memories = JSON.parse(memoriesJson)

        listModel.clear()
        for (var i = 0; i < memories.length; i++) {
            var m = memories[i]
            var tagsStr = ""
            if (m.tags && m.tags.length > 0) {
                tagsStr = m.tags.join(",")
            }
            var desc = ""
            if (m.description) {
                desc = m.description
            } else if (m.content && m.content.description) {
                desc = m.content.description
            }
            listModel.append({
                "id": m.id,
                "type": m.type || "",
                "description": desc,
                "timestamp": m.timestamp || "",
                "source": m.source || "personal",
                "tags": tagsStr
            })
        }

        totalCount = bridge.getTotalCount()

        // 更新筛选器 - 保持当前选中项
        var types = JSON.parse(bridge.getAllTypes())
        var newTypeModel = ["全部"].concat(types)
        var oldTypeIndex = typeBox.currentIndex
        typeBox.model = newTypeModel
        // 尝试恢复选中项
        if (currentTypeFilter !== "") {
            var typeIdx = newTypeModel.indexOf(currentTypeFilter)
            if (typeIdx >= 0) typeBox.currentIndex = typeIdx
        } else {
            typeBox.currentIndex = 0
        }

        var tags = JSON.parse(bridge.getAllTags())
        var newTagModel = ["全部"].concat(tags)
        tagBox.model = newTagModel
        if (currentTagFilter !== "") {
            var tagIdx = newTagModel.indexOf(currentTagFilter)
            if (tagIdx >= 0) tagBox.currentIndex = tagIdx
        } else {
            tagBox.currentIndex = 0
        }
    }

    function loadDetail(memoryId) {
        var memJson = bridge.getMemory(memoryId)
        var mem = JSON.parse(memJson)
        selectedMemory = mem
        if (mem) {
            var desc = ""
            if (mem.description) {
                desc = mem.description
            } else if (mem.content && mem.content.description) {
                desc = mem.content.description
            }
            detailContent.text = desc
            detailType.text = mem.type || ""
            var tagStr = ""
            if (mem.tags) {
                for (var i = 0; i < mem.tags.length; i++) {
                    if (i > 0) tagStr += ", "
                    tagStr += mem.tags[i]
                }
            }
            detailTags.text = tagStr
        }
    }

    function saveMemory() {
        if (!selectedMemoryId) return
        var tags = []
        if (detailTags.text.length > 0) {
            var parts = detailTags.text.split(",")
            for (var i = 0; i < parts.length; i++) {
                var t = parts[i].trim()
                if (t.length > 0) tags.push(t)
            }
        }
        var success = bridge.updateMemory(selectedMemoryId, detailContent.text, detailType.text, selectedMemory.source, tags)
        if (success) {
            statusText.text = "保存成功"
            loadMemories()
        } else {
            statusText.text = "保存失败"
        }
    }

    // 信号处理
    Component.onCompleted: {
        // 获取 source 常量
        sourceConstants = JSON.parse(bridge.getSourceConstants())
        
        bridge.loadingChanged.connect(function(loading) {
            isLoading = loading
        })

        bridge.memoriesLoaded.connect(function(count, elapsed) {
            totalCount = count
            statusText.text = "加载完成: " + count + " 条, 用时 " + elapsed.toFixed(3) + "秒"
            loadMemories()
        })

        bridge.saved.connect(function(elapsed) {
            statusText.text = "已保存 (" + elapsed.toFixed(2) + "s)"
        })

        bridge.similarFound.connect(function(similarJson) {
            var similar = JSON.parse(similarJson)
            if (similar.length > 0) {
                statusText.text = "发现 " + similar.length + " 条相似记忆"
            }
        })

        bridge.errorOccurred.connect(function(error) {
            statusText.text = "错误: " + error
        })
    }
}
