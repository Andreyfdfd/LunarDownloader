from PyQt6.QtCore import QObject, pyqtSignal, pyqtProperty, pyqtSlot


class OrbitController(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._section = 0
        self._query = ""
        self._source = 0
        self._reduced = False
        self._submitted = False

    @pyqtProperty(int, notify=changed)
    def section(self):
        return self._section

    @pyqtProperty(str, notify=changed)
    def query(self):
        return self._query

    @pyqtProperty(int, notify=changed)
    def source(self):
        return self._source

    @pyqtProperty(bool, notify=changed)
    def reduced(self):
        return self._reduced

    @pyqtProperty(bool, notify=changed)
    def submitted(self):
        return self._submitted

    @pyqtSlot(int)
    def navigate(self, value):
        if 0 <= value <= 5 and value != self._section:
            self._section = value
            self.changed.emit()

    @pyqtSlot(str)
    def editQuery(self, value):
        if value != self._query:
            self._query = value
            self._submitted = False
            self.changed.emit()

    @pyqtSlot(int)
    def selectSource(self, value):
        if 0 <= value <= 2 and value != self._source:
            self._source = value
            self.changed.emit()

    @pyqtSlot()
    def submit(self):
        if self._query.strip():
            self._submitted = True
            self.changed.emit()

    @pyqtSlot()
    def toggleMotion(self):
        self._reduced = not self._reduced
        self.changed.emit()

    @pyqtSlot()
    def resetSearch(self):
        self._submitted = False
        self.changed.emit()