import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Class, CourseEnrollment, Gender, Score, Student, Subject, User, UserRole
from app.routers.students import (
    FINAL_SCORE_EXAM_TYPE,
    get_student_academic_record,
    get_student_academic_records,
    get_my_grades,
    score_to_grade_point,
    serialize_students,
)
from app.schemas import StudentAcademicRecordBatchRequest


class StudentAcademicRecordTest(unittest.TestCase):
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
        self.class_obj = Class(name="高一(1)班", grade=10)
        self.db.add_all([self.admin, self.class_obj])
        self.db.flush()

        self.student = Student(
            name="学生甲",
            student_no="S001",
            gender=Gender.MALE,
            class_id=self.class_obj.id,
        )
        self.math = Subject(
            name="数学",
            class_id=self.class_obj.id,
            semester="2026 秋季",
        )
        self.english = Subject(
            name="英语",
            class_id=self.class_obj.id,
            semester="2026 秋季",
        )
        self.physics = Subject(
            name="物理",
            class_id=self.class_obj.id,
            semester="2026 秋季",
            course_type="elective",
        )
        self.db.add_all([self.student, self.math, self.english, self.physics])
        self.db.flush()

        self.student_user = User(
            username=self.student.student_no,
            hashed_password="test",
            real_name=self.student.name,
            role=UserRole.STUDENT.value,
            class_id=self.class_obj.id,
            is_active=True,
        )
        self.db.add(self.student_user)
        self.db.add_all(
            [
                CourseEnrollment(
                    subject_id=subject.id,
                    student_id=self.student.id,
                    class_id=self.class_obj.id,
                    enrollment_type=subject.course_type,
                )
                for subject in [self.math, self.english, self.physics]
            ]
        )

        self.db.add_all(
            [
                Score(
                    student_id=self.student.id,
                    subject_id=self.math.id,
                    class_id=self.class_obj.id,
                    score=80,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester="2026 秋季",
                ),
                Score(
                    student_id=self.student.id,
                    subject_id=self.math.id,
                    class_id=self.class_obj.id,
                    score=90,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester="2026 秋季",
                ),
                Score(
                    student_id=self.student.id,
                    subject_id=self.english.id,
                    class_id=self.class_obj.id,
                    score=70,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester="2026 秋季",
                ),
                Score(
                    student_id=self.student.id,
                    subject_id=self.english.id,
                    class_id=self.class_obj.id,
                    score=100,
                    exam_type="期中考试",
                    semester="2026 秋季",
                ),
            ]
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_grade_point_boundaries(self):
        self.assertEqual(score_to_grade_point(90), 4.0)
        self.assertEqual(score_to_grade_point(85), 3.7)
        self.assertEqual(score_to_grade_point(82), 3.3)
        self.assertEqual(score_to_grade_point(60), 1.0)
        self.assertEqual(score_to_grade_point(59.9), 0.0)

    def test_student_list_and_detail_use_latest_final_score_per_course(self):
        summary = serialize_students([self.student], self.db)[0]
        self.assertEqual(summary.final_score_count, 2)
        self.assertEqual(summary.gpa, 3.0)

        record = get_student_academic_record(self.student.id, self.db, self.admin)
        self.assertEqual(record.course_count, 2)
        self.assertEqual(record.gpa, 3.0)
        self.assertEqual(
            {item.subject_name: item.final_score for item in record.courses},
            {"数学": 90, "英语": 70},
        )

    def test_batch_academic_records_support_selected_students(self):
        records = get_student_academic_records(
            StudentAcademicRecordBatchRequest(student_ids=[self.student.id, self.student.id]),
            self.db,
            self.admin,
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].student_id, self.student.id)
        self.assertEqual(records[0].course_count, 2)

        with self.assertRaises(HTTPException) as context:
            get_student_academic_records(
                StudentAcademicRecordBatchRequest(student_ids=[]),
                self.db,
                self.admin,
            )
        self.assertEqual(context.exception.status_code, 400)

    def test_student_can_view_all_own_courses_and_current_gpa(self):
        record = get_my_grades(self.db, self.student_user)

        self.assertEqual(record.student_id, self.student.id)
        self.assertEqual(record.total_course_count, 3)
        self.assertEqual(record.graded_course_count, 2)
        self.assertEqual(record.gpa, 3.0)
        course_map = {item.subject_name: item for item in record.courses}
        self.assertEqual(course_map["数学"].final_score, 90)
        self.assertEqual(course_map["数学"].grade_point, 4.0)
        self.assertIsNone(course_map["物理"].final_score)
        self.assertIsNone(course_map["物理"].grade_point)

    def test_non_student_cannot_use_my_grades(self):
        with self.assertRaises(HTTPException) as context:
            get_my_grades(self.db, self.admin)
        self.assertEqual(context.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
