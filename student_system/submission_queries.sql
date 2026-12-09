-- Run in pgAdmin while connected to student_db.
-- Student columns in the requested display order.
SELECT id, jcr_student__id, jcr_first_name, jcr_middle_name, jcr_last_name,
       jcr_age, jcr_email, jcr_year_level, jcr_course, jcr_address
FROM public.students
ORDER BY id;

-- Teacher records.
SELECT id, jcr_teacher_id, jcr_first_name, jcr_middle_name, jcr_last_name,
       jcr_age, jcr_email, jcr_department, jcr_address
FROM public.teachers
ORDER BY id;

-- Equivalent to the first directory page (10 records).
SELECT id, jcr_student__id, jcr_first_name, jcr_middle_name, jcr_last_name,
       jcr_age, jcr_email, jcr_year_level, jcr_course, jcr_address
FROM public.students ORDER BY id LIMIT 10 OFFSET 0;
SELECT * FROM public.teachers ORDER BY id LIMIT 10 OFFSET 0;

-- Counts and migration history.
SELECT COUNT(*) AS student_count FROM public.students;
SELECT COUNT(*) AS teacher_count FROM public.teachers;
SELECT app, name, applied FROM django_migrations
WHERE app = 'students' ORDER BY name;
