-- Run in pgAdmin while connected to student_db.
-- Student columns in the requested display order.
SELECT jcr_student_id AS "Student ID", jcr_name AS "Full Name",
       jcr_age AS "Age", jcr_email AS "Email", jcr_course AS "Course",
       jcr_year_level AS "Year Level"
FROM public.students
ORDER BY jcr_student_id, id;

-- Teacher records.
SELECT jcr_teacher_id AS "Teacher ID", jcr_name AS "Full Name",
       jcr_age AS "Age", jcr_email AS "Email",
       jcr_department AS "Department", jcr_subject AS "Subject", jcr_address AS "Address"
FROM public.teachers
ORDER BY jcr_teacher_id, id;

-- Equivalent to the first directory page (10 records).
SELECT * FROM public.students ORDER BY jcr_student_id, id LIMIT 10 OFFSET 0;
SELECT * FROM public.teachers ORDER BY jcr_teacher_id, id LIMIT 10 OFFSET 0;

-- Counts and migration history.
SELECT COUNT(*) AS student_count FROM public.students;
SELECT COUNT(*) AS teacher_count FROM public.teachers;
SELECT app, name, applied FROM django_migrations
WHERE app = 'students' ORDER BY name;
