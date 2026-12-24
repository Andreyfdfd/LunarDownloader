from PyQt6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QThread,
    Qt,
    pyqtProperty,
    pyqtSignal,
    pyqtSlot,
)


MAX_RESULTS = 1000


class SearchResultModel(QAbstractListModel):
    countChanged = pyqtSignal()

    ResultRole = int(Qt.ItemDataRole.UserRole) + 1

    def __init__(self, parent=None):
        super().__init__(parent)

        self._items = []
        self._ids = set()

    def _assert_thread(self):
        if QThread.currentThread() != self.thread():
            raise RuntimeError("Model mutation outside owner thread")

    def roleNames(self):
        return {
            self.ResultRole: b"result"
        }

    def rowCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0

        return len(self._items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None

        row = index.row()

        if not 0 <= row < len(self._items):
            return None

        if role == self.ResultRole:
            return dict(self._items[row])

        if role == Qt.ItemDataRole.DisplayRole:
            return self._items[row].get("title", "")

        return None

    @pyqtProperty(int, notify=countChanged)
    def count(self):
        return len(self._items)

    @pyqtSlot(int, result="QVariantMap")
    def get(self, row):
        if 0 <= row < len(self._items):
            return dict(self._items[row])

        return {}

    def snapshot(self):
        return [dict(item) for item in self._items]

    def append_batch(self, batch, limit=MAX_RESULTS):
        self._assert_thread()

        if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
            raise ValueError("Invalid model limit")

        pending = []
        pending_ids = set()

        for item in batch:
            if len(self._items) + len(pending) >= limit:
                break

            value = (
                item.to_dict()
                if hasattr(item, "to_dict")
                else dict(item)
            )

            identifier = value.get("id")

            if not isinstance(identifier, str) or not identifier:
                continue

            if identifier in self._ids or identifier in pending_ids:
                continue

            pending_ids.add(identifier)
            pending.append(value)

        if not pending:
            return 0

        first = len(self._items)
        last = first + len(pending) - 1

        self.beginInsertRows(QModelIndex(), first, last)

        self._items.extend(pending)
        self._ids.update(pending_ids)

        self.endInsertRows()
        self.countChanged.emit()

        return len(pending)

    def clear(self):
        self._assert_thread()

        if not self._items:
            return

        self.beginResetModel()

        self._items.clear()
        self._ids.clear()

        self.endResetModel()
        self.countChanged.emit()