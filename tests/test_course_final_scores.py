import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Class, CourseEnrollment, Score, Semester, Student, Subject, User, UserRole
from app.routers.scores import (
    FINAL_SCORE_EXAM_TYPE,
    get_course_final_scores,
    get_scores,
    update_course_final_scores,
)
from app.schemas import CourseFinalScoreItem, CourseFinalScoreUpdateRequest


class CourseFinalScoresTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()

        self.admin = User(
            username="admin",
            hashed_password="test",
            real_name="Administrator",
            role=UserRole.ADMIN.value,
            is_active=True,
        )
        class_obj = Class(name="测试班", grade=1)
        semester = Semester(name="2026 秋季", year=2026, is_active=True)
        self.db.add_all([self.admin, class_obj, semester])
        self.db.flush()

        self.subject = Subject(
            name="数学",
            class_id=class_obj.id,
            semester_id=semester.id,
            semester=semester.name,
        )
        self.students = [
            Student(name="学生甲", student_no="S001", class_id=class_obj.id),
            Student(name="学生乙", student_no="S002", class_id=class_obj.id),
        ]
        outsider = Student(name="非课程学生", student_no="S003", class_id=class_obj.id)
        self.db.add_all([self.subject, *self.students, outsider])
        self.db.flush()
        self.outsider_id = outsider.id

        self.db.add_all(
            [
                CourseEnrollment(
                    subject_id=self.subject.id,
                    student_id=student.id,
                    class_id=class_obj.id,
                    enrollment_type="required",
                    can_remove=False,
                )
                for student in self.students
            ]
        )
        self.student_user = User(
            username=self.students[0].student_no,
            hashed_password="test",
            real_name=self.students[0].name,
            role=UserRole.STUDENT.value,
            class_id=class_obj.id,
            is_active=True,
        )
        self.db.add(self.student_user)
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_final_scores_can_be_created_updated_and_cleared(self):
        initial = get_course_final_scores(self.subject.id, self.db, self.admin)
        self.assertEqual([item.score for item in initial.students], [None, None])

        created = update_course_final_scores(
            self.subject.id,
            CourseFinalScoreUpdateRequest(
                scores=[
                    CourseFinalScoreItem(student_id=self.students[0].id, score=88.5),
                    CourseFinalScoreItem(student_id=self.students[1].id, score=59),
                ]
            ),
            self.db,
            self.admin,
        )
        self.assertEqual([item.score for item in created.students], [88.5, 59])
        self.assertEqual(
            self.db.query(Score).filter(Score.exam_type == FINAL_SCORE_EXAM_TYPE).count(),
            2,
        )

        updated = update_course_final_scores(
            self.subject.id,
            CourseFinalScoreUpdateRequest(
                scores=[
                    CourseFinalScoreItem(student_id=self.students[0].id, score=92),
                    CourseFinalScoreItem(student_id=self.students[1].id, score=None),
                ]
            ),
            self.db,
            self.admin,
        )
        self.assertEqual([item.score for item in updated.students], [92, None])
        self.assertEqual(
            self.db.query(Score).filter(Score.exam_type == FINAL_SCORE_EXAM_TYPE).count(),
            1,
        )

    def test_student_outside_course_roster_is_rejected(self):
        with self.assertRaises(HTTPException) as context:
            update_course_final_scores(
                self.subject.id,
                CourseFinalScoreUpdateRequest(
                    scores=[CourseFinalScoreItem(student_id=self.outsider_id, score=80)]
                ),
                self.db,
                self.admin,
            )
        self.assertEqual(context.exception.status_code, 400)

    def test_student_score_list_only_returns_their_final_scores(self):
        self.db.add_all(
            [
                Score(
                    student_id=self.students[0].id,
                    subject_id=self.subject.id,
                    class_id=self.subject.class_id,
                    score=76,
                    exam_type="平时成绩",
                    semester=self.subject.semester,
                ),
                Score(
                    student_id=self.students[0].id,
                    subject_id=self.subject.id,
                    class_id=self.subject.class_id,
                    score=88,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester=self.subject.semester,
                ),
                Score(
                    student_id=self.students[1].id,
                    subject_id=self.subject.id,
                    class_id=self.subject.class_id,
                    score=95,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester=self.subject.semester,
                ),
            ]
        )
        self.db.commit()

        result = get_scores(
            student_id=self.students[1].id,
            exam_type="平时成绩",
            db=self.db,
            current_user=self.student_user,
        )

        self.assertEqual(result.total, 1)
        self.assertEqual([item.student_id for item in result.data], [self.students[0].id])
        self.assertEqual([item.exam_type for item in result.data], [FINAL_SCORE_EXAM_TYPE])

    def test_teacher_score_list_only_returns_their_courses(self):
        teacher = User(
            username="teacher-a",
            hashed_password="test",
            real_name="教师甲",
            role=UserRole.TEACHER.value,
            is_active=True,
        )
        other_teacher = User(
            username="teacher-b",
            hashed_password="test",
            real_name="教师乙",
            role=UserRole.TEACHER.value,
            is_active=True,
        )
        self.db.add_all([teacher, other_teacher])
        self.db.flush()
        self.subject.teacher_id = teacher.id
        other_subject = Subject(
            name="物理",
            teacher_id=other_teacher.id,
            class_id=self.subject.class_id,
            semester=self.subject.semester,
        )
        self.db.add(other_subject)
        self.db.flush()
        self.db.add_all(
            [
                Score(
                    student_id=self.students[0].id,
                    subject_id=self.subject.id,
                    class_id=self.subject.class_id,
                    score=88,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester=self.subject.semester,
                ),
                Score(
                    student_id=self.students[0].id,
                    subject_id=other_subject.id,
                    class_id=self.subject.class_id,
                    score=91,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester=self.subject.semester,
                ),
            ]
        )
        self.db.commit()

        result = get_scores(db=self.db, current_user=teacher)

        self.assertEqual(result.total, 1)
        self.assertEqual([item.subject_id for item in result.data], [self.subject.id])


if __name__ == "__main__":
    unittest.main()
