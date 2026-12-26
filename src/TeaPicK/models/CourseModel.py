class CourseModel:
    def __init__(self, courseName: str, courseNo: str, groupId=None):
        self.courseName = courseName
        self.courseNo = courseNo
        self.courseId = None
        self.groupId = groupId

        self._is_selected = False

    def getCourseName(self):
        return self.courseName

    def setCourseName(self, courseName):
        self.courseName = courseName

    def getCourseNo(self):
        return self.courseNo

    def setCourseNo(self, courseNo):
        self.courseNo = courseNo

    def isSelected(self) -> bool:
        return self._is_selected

    def Selected(self):
        self._is_selected = True

    def setSelected(self, selected: bool):
        self._is_selected = bool(selected)

    def getCourseId(self):
        return self.courseId

    def setCourseId(self, courseId):
        self.courseId = courseId

    def getGroupId(self):
        return self.groupId

    def setGroupId(self, groupId):
        self.groupId = groupId

    def __str__(self):
        return f'{self.courseName}[{self.courseNo}]'
