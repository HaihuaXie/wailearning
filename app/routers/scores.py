from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.auth import get_current_active_user
from app.course_access import ensure_course_access, get_accessible_course_ids, get_enrolled_students
from app.database import get_db
from app.models import CourseExamWeight, Score, Student, Subject, User, UserRole
from app.routers.classes import get_accessible_class_ids
from app.schemas import (
    CourseExamWeightResponse,
    CourseExamWeightUpdateRequest,
    CourseFinalScoreResponse,
    CourseFinalScoreStudentResponse,
    CourseFinalScoreUpdateRequest,
    ScoreCreate,
    ScoreListResponse,
    ScoreResponse,
    ScoreUpdate,
)


router = APIRouter(prefix="/api/scores", tags=["成绩管理"])
FINAL_SCORE_EXAM_TYPE = "最终成绩"


def _ensure_score_write_access(current_user: User):
    if current_user.role == UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Students cannot modify scores.")


def _resolve_current_student(current_user: User, db: Session) -> Student:
    """Return the student profile linked to a student login.

    Student logins use the student number as their username.  Keep this lookup
    in the scores router as well as the student-record router so that the
    general score endpoint cannot be used to bypass the student grade view.
    """
    query = db.query(Student).filter(Student.student_no == current_user.username)
    if current_user.class_id is not None:
        query = query.filter(Student.class_id == current_user.class_id)

    students = query.order_by(Student.id.asc()).limit(2).all()
    if not students:
        raise HTTPException(status_code=404, detail="当前账号尚未关联学生档案，请联系管理员")
    if len(students) > 1:
        raise HTTPException(status_code=409, detail="当前账号对应多个学生档案，请联系管理员处理")
    return students[0]


def _ensure_score_access(score: Score, current_user: User, db: Session) -> None:
    """Check access through the score's course, never only its class."""
    try:
        ensure_course_access(score.subject_id, current_user, db)
    except ValueError:
        raise HTTPException(status_code=404, detail="Course not found.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="You do not have access to this score.")


def _serialize_score(score: Score) -> ScoreResponse:
    return ScoreResponse(
        id=score.id,
        student_id=score.student_id,
        subject_id=score.subject_id,
        class_id=score.class_id,
        score=score.score,
        exam_type=score.exam_type,
        exam_date=score.exam_date,
        semester=score.semester,
        created_at=score.created_at,
        student_name=score.student.name if score.student else None,
        subject_name=score.subject.name if score.subject else None,
        class_name=score.class_obj.name if score.class_obj else None,
    )


def _serialize_exam_weight(item: CourseExamWeight) -> CourseExamWeightResponse:
    return CourseExamWeightResponse(
        id=item.id,
        subject_id=item.subject_id,
        exam_type=item.exam_type,
        weight=item.weight,
    )


def _course_semester_label(subject: Subject) -> str:
    if subject.semester_obj and subject.semester_obj.name:
        return subject.semester_obj.name
    return subject.semester or "未设置学期"


def _build_course_final_score_response(subject: Subject, db: Session) -> CourseFinalScoreResponse:
    enrollments = get_enrolled_students(subject.id, db)
    semester = _course_semester_label(subject)
    student_ids = [item.student_id for item in enrollments]
    scores_by_student = {}

    if student_ids:
        final_scores = (
            db.query(Score)
            .filter(
                Score.subject_id == subject.id,
                Score.student_id.in_(student_ids),
                Score.semester == semester,
                Score.exam_type == FINAL_SCORE_EXAM_TYPE,
            )
            .order_by(Score.id.desc())
            .all()
        )
        for score in final_scores:
            scores_by_student.setdefault(score.student_id, score)

    return CourseFinalScoreResponse(
        subject_id=subject.id,
        subject_name=subject.name,
        class_id=subject.class_id,
        class_name=subject.class_obj.name if subject.class_obj else None,
        semester=semester,
        students=[
            CourseFinalScoreStudentResponse(
                student_id=enrollment.student_id,
                student_name=enrollment.student.name,
                student_no=enrollment.student.student_no,
                score_id=scores_by_student.get(enrollment.student_id).id
                if scores_by_student.get(enrollment.student_id)
                else None,
                score=scores_by_student.get(enrollment.student_id).score
                if scores_by_student.get(enrollment.student_id)
                else None,
            )
            for enrollment in enrollments
            if enrollment.student
        ],
    )


def _validate_score_uniqueness(
    db: Session,
    *,
    student_id: int,
    subject_id: int,
    semester: str,
    exam_type: str,
    exclude_score_id: Optional[int] = None,
) -> None:
    query = db.query(Score).filter(
        Score.student_id == student_id,
        Score.subject_id == subject_id,
        Score.semester == semester,
        Score.exam_type == exam_type,
    )
    if exclude_score_id is not None:
        query = query.filter(Score.id != exclude_score_id)

    existing = query.first()
    if existing:
        raise HTTPException(status_code=400, detail="同一学生在该课程下的同一考试类型成绩不能重复录入。")


@router.get("", response_model=ScoreListResponse)
def get_scores(
    class_id: Optional[int] = None,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    semester: Optional[str] = None,
    exam_type: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    class_ids = get_accessible_class_ids(current_user, db)
    query = db.query(Score).filter(Score.class_id.in_(class_ids))

    # A student may only retrieve their own published final scores.  Do not
    # trust request filters here: callers could otherwise omit or replace them
    # and receive classmates' course/exam records.
    if current_user.role == UserRole.STUDENT:
        student = _resolve_current_student(current_user, db)
        query = query.filter(
            Score.student_id == student.id,
            Score.exam_type == FINAL_SCORE_EXAM_TYPE,
        )
    elif current_user.role == UserRole.TEACHER:
        # A course teacher may share a class with other teachers, but must not
        # see their courses' score records.
        query = query.filter(Score.subject_id.in_(get_accessible_course_ids(current_user, db)))

    if class_id:
        if class_id not in class_ids:
            raise HTTPException(status_code=403, detail="You do not have access to this class.")
        query = query.filter(Score.class_id == class_id)
    if student_id:
        query = query.filter(Score.student_id == student_id)
    if subject_id:
        ensure_course_access(subject_id, current_user, db)
        query = query.filter(Score.subject_id == subject_id)
    if semester:
        query = query.filter(Score.semester == semester)
    if exam_type:
        query = query.filter(Score.exam_type == exam_type)

    total = query.count()
    scores = query.order_by(Score.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return ScoreListResponse(total=total, data=[_serialize_score(score) for score in scores])


@router.post("", response_model=ScoreResponse)
def create_score(
    score_data: ScoreCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_score_write_access(current_user)
    class_ids = get_accessible_class_ids(current_user, db)
    if score_data.class_id not in class_ids:
        raise HTTPException(status_code=403, detail="You do not have access to this class.")

    student = db.query(Student).filter(Student.id == score_data.student_id).first()
    if not student or student.class_id != score_data.class_id:
        raise HTTPException(status_code=400, detail="Student not found in the selected class.")

    try:
        subject = ensure_course_access(score_data.subject_id, current_user, db)
    except ValueError:
        raise HTTPException(status_code=400, detail="Course not found.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="You do not have access to this course.")
    if subject.class_id and subject.class_id != score_data.class_id:
        raise HTTPException(status_code=400, detail="The selected course does not belong to this class.")

    _validate_score_uniqueness(
        db,
        student_id=score_data.student_id,
        subject_id=score_data.subject_id,
        semester=score_data.semester,
        exam_type=score_data.exam_type,
    )

    score = Score(
        student_id=score_data.student_id,
        subject_id=score_data.subject_id,
        class_id=score_data.class_id,
        score=score_data.score,
        exam_type=score_data.exam_type,
        exam_date=score_data.exam_date,
        semester=score_data.semester,
    )
    db.add(score)
    db.commit()
    db.refresh(score)
    return _serialize_score(score)


@router.get("/weights/{subject_id}", response_model=list[CourseExamWeightResponse])
def get_course_exam_weights(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ensure_course_access(subject_id, current_user, db)
    items = (
        db.query(CourseExamWeight)
        .filter(CourseExamWeight.subject_id == subject_id)
        .order_by(CourseExamWeight.exam_type.asc())
        .all()
    )
    return [_serialize_exam_weight(item) for item in items]


@router.put("/weights/{subject_id}", response_model=list[CourseExamWeightResponse])
def update_course_exam_weights(
    subject_id: int,
    payload: CourseExamWeightUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_score_write_access(current_user)
    ensure_course_access(subject_id, current_user, db)

    if not payload.items:
        db.query(CourseExamWeight).filter(CourseExamWeight.subject_id == subject_id).delete()
        db.commit()
        return []

    seen_exam_types = set()
    total_weight = 0.0
    normalized_items = []
    for item in payload.items:
        exam_type = item.exam_type.strip()
        if not exam_type:
            raise HTTPException(status_code=400, detail="考试类型不能为空。")
        normalized_key = exam_type.lower()
        if normalized_key in seen_exam_types:
            raise HTTPException(status_code=400, detail="考试类型不能重复。")
        if item.weight <= 0:
            raise HTTPException(status_code=400, detail="考试占比必须大于 0。")
        seen_exam_types.add(normalized_key)
        total_weight += item.weight
        normalized_items.append((exam_type, item.weight))

    if round(total_weight, 2) != 100:
        raise HTTPException(status_code=400, detail="考试占比总和必须等于 100。")

    db.query(CourseExamWeight).filter(CourseExamWeight.subject_id == subject_id).delete()
    for exam_type, weight in normalized_items:
        db.add(CourseExamWeight(subject_id=subject_id, exam_type=exam_type, weight=weight))
    db.commit()

    items = (
        db.query(CourseExamWeight)
        .filter(CourseExamWeight.subject_id == subject_id)
        .order_by(CourseExamWeight.exam_type.asc())
        .all()
    )
    return [_serialize_exam_weight(item) for item in items]


@router.get("/final/{subject_id}", response_model=CourseFinalScoreResponse)
def get_course_final_scores(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    subject = ensure_course_access(subject_id, current_user, db)
    if subject.class_id is None:
        raise HTTPException(status_code=400, detail="课程尚未关联班级，无法录入最终成绩。")
    return _build_course_final_score_response(subject, db)


@router.put("/final/{subject_id}", response_model=CourseFinalScoreResponse)
def update_course_final_scores(
    subject_id: int,
    payload: CourseFinalScoreUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_score_write_access(current_user)
    subject = ensure_course_access(subject_id, current_user, db)
    if subject.class_id is None:
        raise HTTPException(status_code=400, detail="课程尚未关联班级，无法录入最终成绩。")

    enrollments = get_enrolled_students(subject_id, db)
    enrollment_by_student = {item.student_id: item for item in enrollments}
    semester = _course_semester_label(subject)
    seen_student_ids = set()

    for item in payload.scores:
        if item.student_id in seen_student_ids:
            raise HTTPException(status_code=400, detail=f"学生 ID {item.student_id} 在提交数据中重复。")
        seen_student_ids.add(item.student_id)

        enrollment = enrollment_by_student.get(item.student_id)
        if not enrollment:
            raise HTTPException(status_code=400, detail=f"学生 ID {item.student_id} 不在该课程学生名单中。")

    for item in payload.scores:
        enrollment = enrollment_by_student[item.student_id]
        existing_scores = (
            db.query(Score)
            .filter(
                Score.student_id == item.student_id,
                Score.subject_id == subject_id,
                Score.semester == semester,
                Score.exam_type == FINAL_SCORE_EXAM_TYPE,
            )
            .order_by(Score.id.desc())
            .all()
        )
        existing_score = existing_scores[0] if existing_scores else None

        if item.score is None:
            for score in existing_scores:
                db.delete(score)
            continue

        if existing_score:
            existing_score.score = item.score
            existing_score.class_id = enrollment.class_id
            for duplicate in existing_scores[1:]:
                db.delete(duplicate)
        else:
            db.add(
                Score(
                    student_id=item.student_id,
                    subject_id=subject_id,
                    class_id=enrollment.class_id,
                    score=item.score,
                    exam_type=FINAL_SCORE_EXAM_TYPE,
                    semester=semester,
                )
            )

    db.commit()
    return _build_course_final_score_response(subject, db)


@router.put("/{score_id}", response_model=ScoreResponse)
def update_score(
    score_id: int,
    score_data: ScoreUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_score_write_access(current_user)
    score = db.query(Score).filter(Score.id == score_id).first()
    if not score:
        raise HTTPException(status_code=404, detail="Score not found.")

    _ensure_score_access(score, current_user, db)

    if score_data.score is not None:
        score.score = score_data.score
    next_exam_type = score_data.exam_type if score_data.exam_type is not None else score.exam_type
    next_semester = score_data.semester if score_data.semester is not None else score.semester

    _validate_score_uniqueness(
        db,
        student_id=score.student_id,
        subject_id=score.subject_id,
        semester=next_semester,
        exam_type=next_exam_type,
        exclude_score_id=score.id,
    )

    if score_data.exam_type is not None:
        score.exam_type = score_data.exam_type
    if score_data.semester is not None:
        score.semester = score_data.semester
    if score_data.exam_date is not None:
        score.exam_date = score_data.exam_date

    db.commit()
    db.refresh(score)
    return _serialize_score(score)


@router.delete("/{score_id}")
def delete_score(
    score_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_score_write_access(current_user)
    score = db.query(Score).filter(Score.id == score_id).first()
    if not score:
        raise HTTPException(status_code=404, detail="Score not found.")

    _ensure_score_access(score, current_user, db)

    db.delete(score)
    db.commit()
    return {"message": "Score deleted successfully."}


@router.get("/student/{student_id}")
def get_student_scores(
    student_id: int,
    semester: Optional[str] = None,
    subject_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    class_ids = get_accessible_class_ids(current_user, db)
    if student.class_id not in class_ids:
        raise HTTPException(status_code=403, detail="You do not have access to this student.")

    query = db.query(Score).filter(Score.student_id == student_id)
    if current_user.role == UserRole.TEACHER:
        query = query.filter(Score.subject_id.in_(get_accessible_course_ids(current_user, db)))
    if semester:
        query = query.filter(Score.semester == semester)
    if subject_id:
        ensure_course_access(subject_id, current_user, db)
        query = query.filter(Score.subject_id == subject_id)

    scores = query.all()
    return [
        {
            "id": score.id,
            "subject_id": score.subject_id,
            "subject_name": score.subject.name if score.subject else None,
            "score": score.score,
            "exam_type": score.exam_type,
            "semester": score.semester,
        }
        for score in scores
    ]


@router.post("/batch")
async def create_scores_batch(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_score_write_access(current_user)
    import json

    body = await request.body()
    body_str = body.decode("utf-8").replace("\x00", "").replace("\ufeff", "")

    try:
        data = json.loads(body_str)
        scores_list = data.get("scores", []) if isinstance(data, dict) else data
    except Exception as exc:
        return {"success": 0, "failed": 1, "errors": [f"JSON parse error: {exc}"]}

    if not scores_list:
        return {"success": 0, "failed": 0, "errors": ["No valid score data found."]}

    class_ids = get_accessible_class_ids(current_user, db)
    accessible_course_ids = set(get_accessible_course_ids(current_user, db))
    results = []
    errors = []
    seen_keys = set()

    for index, score_data in enumerate(scores_list, 1):
        if not isinstance(score_data, dict):
            errors.append(f"Row {index}: invalid record format.")
            continue

        class_id = score_data.get("class_id")
        if class_id not in class_ids:
            errors.append(f"Row {index}: no access to the selected class.")
            continue

        student_no = score_data.get("student_no")
        subject_id = score_data.get("subject_id")
        if not student_no:
            errors.append(f"Row {index}: missing student number.")
            continue
        if not subject_id:
            errors.append(f"Row {index}: missing course ID.")
            continue
        if subject_id not in accessible_course_ids:
            errors.append(f"Row {index}: no access to the selected course.")
            continue

        student = db.query(Student).filter(Student.student_no == student_no, Student.class_id == class_id).first()
        if not student:
            errors.append(f"Row {index}: student {student_no} not found in class.")
            continue

        subject = db.query(Subject).filter(Subject.id == subject_id).first()
        if not subject:
            errors.append(f"Row {index}: course not found.")
            continue
        if subject.class_id and subject.class_id != class_id:
            errors.append(f"Row {index}: selected course does not belong to this class.")
            continue

        exam_type = score_data.get("exam_type", "期中考试")
        semester = score_data.get("semester", "")
        dedupe_key = (student.id, subject_id, semester, exam_type)
        if dedupe_key in seen_keys:
            errors.append(f"Row {index}: duplicate score for the same student and exam type in this batch.")
            continue

        try:
            _validate_score_uniqueness(
                db,
                student_id=student.id,
                subject_id=subject_id,
                semester=semester,
                exam_type=exam_type,
            )
        except HTTPException as exc:
            errors.append(f"Row {index}: {exc.detail}")
            continue

        try:
            score_value = float(score_data.get("score"))
        except (TypeError, ValueError):
            errors.append(f"Row {index}: invalid score value.")
            continue

        if score_value < 0 or score_value > 100:
            errors.append(f"Row {index}: score must be between 0 and 100.")
            continue

        exam_date = score_data.get("exam_date")
        if isinstance(exam_date, str) and exam_date:
            try:
                exam_date = datetime.fromisoformat(exam_date.replace("Z", "+00:00"))
            except ValueError:
                exam_date = None

        db.add(
            Score(
                student_id=student.id,
                subject_id=subject_id,
                class_id=class_id,
                score=score_value,
                exam_type=exam_type,
                exam_date=exam_date,
                semester=semester,
            )
        )
        seen_keys.add(dedupe_key)
        results.append(f"{student.name}-{subject.name}")

    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        errors.append(f"Database error: {exc}")

    return {"success": len(results), "failed": len(errors), "errors": errors}
