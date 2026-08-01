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


if __name__ == "__main__":
    unittest.main()
