from dataclasses import dataclass, field


@dataclass
class CourseModel:
    courseName: str
    courseNo: str
    groupId: str | None = None
    courseId: str | None = None
    _is_selected: bool = field(default=False, init=False, repr=False)

    def getCourseName(self) -> str:
        return self.courseName

    def setCourseName(self, courseName: str) -> None:
        self.courseName = courseName

    def getCourseNo(self) -> str:
        return self.courseNo

    def setCourseNo(self, courseNo: str) -> None:
        self.courseNo = courseNo

    def isSelected(self) -> bool:
        return self._is_selected

    def Selected(self) -> None:
        self._is_selected = True

    def setSelected(self, selected: bool) -> None:
        self._is_selected = bool(selected)

    def getCourseId(self) -> str | None:
        return self.courseId

    def setCourseId(self, courseId: str | None) -> None:
        self.courseId = courseId

    def getGroupId(self) -> str | None:
        return self.groupId

    def setGroupId(self, groupId: str | None) -> None:
        self.groupId = groupId

    def to_dict(self) -> dict[str, str]:
        data = {
            "courseName": self.courseName,
            "courseNo": self.courseNo,
        }
        if self.groupId not in (None, ""):
            data["groupId"] = str(self.groupId).strip()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "CourseModel":
        if not isinstance(data, dict):
            raise ValueError("课程数据必须为字典")
        course_no = str(data.get("courseNo", "")).strip()
        if not course_no:
            raise ValueError("课程数据缺少有效的 courseNo")
        course_name = str(data.get("courseName", "")).strip() or course_no
        raw_group_id = data.get("groupId")
        group_id = str(raw_group_id).strip() if raw_group_id not in (None, "") else None
        raw_course_id = data.get("courseId")
        course_id = str(raw_course_id).strip() if raw_course_id not in (None, "") else None
        return cls(
            courseName=course_name,
            courseNo=course_no,
            groupId=group_id,
            courseId=course_id,
        )

    def __str__(self) -> str:
        return f"{self.courseName}[{self.courseNo}]"
