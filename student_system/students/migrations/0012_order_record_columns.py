"""Reorder columns inside the existing tables, retaining their primary keys.

PostgreSQL appends new columns. Stage copies in the requested order, replace
only the non-key columns, and restore their constraints/indexes atomically.
No table is created, renamed, or replaced.
"""
from django.db import migrations


COLUMN_ORDER = {
    'students': (
        'id', 'jcr_student__id', 'jcr_first_name', 'jcr_middle_name', 'jcr_last_name',
        'jcr_age', 'jcr_email', 'jcr_year_level', 'jcr_course', 'jcr_address',
    ),
    'teachers': (
        'id', 'jcr_teacher_id', 'jcr_first_name', 'jcr_middle_name', 'jcr_last_name',
        'jcr_age', 'jcr_email', 'jcr_department', 'jcr_address',
    ),
}

PREVIOUS_ORDER = {
    'students': (
        'id', 'jcr_course', 'jcr_email', 'jcr_age', 'jcr_student__id', 'jcr_year_level',
        'jcr_address', 'jcr_first_name', 'jcr_last_name', 'jcr_middle_name',
    ),
    'teachers': (
        'id', 'jcr_teacher_id', 'jcr_age', 'jcr_email', 'jcr_department',
        'jcr_first_name', 'jcr_last_name', 'jcr_middle_name', 'jcr_address',
    ),
}


def reorder(schema_editor, orders):
    if schema_editor.connection.vendor != 'postgresql':
        raise RuntimeError('Record column ordering requires PostgreSQL.')
    quote = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for table, order in orders.items():
            relation = f'{quote("public")}.{quote(table)}'
            cursor.execute(f'LOCK TABLE {relation} IN ACCESS EXCLUSIVE MODE')
            cursor.execute('SELECT %s::regclass::oid', [f'public.{table}'])
            original_oid = cursor.fetchone()[0]
            cursor.execute('''
                SELECT a.attname, format_type(a.atttypid, a.atttypmod),
                       a.attnotnull, pg_get_expr(d.adbin, d.adrelid),
                       col_description(a.attrelid, a.attnum), a.attacl,
                       a.attidentity, a.attgenerated
                FROM pg_attribute a
                LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
                WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
                ORDER BY a.attnum
            ''', [original_oid])
            columns = cursor.fetchall()
            names = [column[0] for column in columns]
            if names == list(order):
                continue
            if set(names) != set(order) or names[0] != 'id':
                raise RuntimeError(f'Unexpected columns in {table}; no changes applied.')
            metadata = {column[0]: column for column in columns}
            if any(column[5] or column[6] or column[7] for column in columns if column[0] != 'id'):
                raise RuntimeError(f'Unsupported column grants/generated values in {table}.')
            select_columns = ', '.join(quote(name) for name in order)
            cursor.execute(f'SELECT {select_columns} FROM {relation} ORDER BY {quote("id")}')
            original_rows = cursor.fetchall()
            cursor.execute('''
                SELECT conname, pg_get_constraintdef(oid, true)
                FROM pg_constraint WHERE conrelid = %s AND contype IN ('u', 'c', 'f', 'x')
                ORDER BY conname
            ''', [original_oid])
            constraints = cursor.fetchall()
            cursor.execute('''
                SELECT pg_get_indexdef(i.indexrelid)
                FROM pg_index i
                WHERE i.indrelid = %s AND NOT i.indisprimary
                  AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)
                ORDER BY i.indexrelid
            ''', [original_oid])
            indexes = [row[0] for row in cursor.fetchall()]

            temporary = {name: f'_jcr_order_{position}' for position, name in enumerate(order[1:])}
            additions = ', '.join(f'ADD COLUMN {quote(temporary[name])} {metadata[name][1]}'
                                  for name in order[1:])
            cursor.execute(f'ALTER TABLE {relation} {additions}')
            assignments = ', '.join(f'{quote(temp)} = {quote(name)}' for name, temp in temporary.items())
            cursor.execute(f'UPDATE {relation} SET {assignments}')
            differences = ' OR '.join(f'{quote(temp)} IS DISTINCT FROM {quote(name)}' for name, temp in temporary.items())
            cursor.execute(f'SELECT COUNT(*) FROM {relation} WHERE {differences}')
            if cursor.fetchone()[0]:
                raise RuntimeError(f'Column copy verification failed for {table}.')

            drops = ', '.join(f'DROP COLUMN {quote(name)}' for name in order[1:])
            cursor.execute(f'ALTER TABLE {relation} {drops}')
            for name, temp in temporary.items():
                cursor.execute(f'ALTER TABLE {relation} RENAME COLUMN {quote(temp)} TO {quote(name)}')
            alterations = []
            for name in order[1:]:
                _, _, not_null, default, comment, *_ = metadata[name]
                if not_null:
                    alterations.append(f'ALTER COLUMN {quote(name)} SET NOT NULL')
                if default is not None:
                    alterations.append(f'ALTER COLUMN {quote(name)} SET DEFAULT {default}')
                if comment is not None:
                    cursor.execute(f'COMMENT ON COLUMN {relation}.{quote(name)} IS {schema_editor.quote_value(comment)}')
            if alterations:
                cursor.execute(f'ALTER TABLE {relation} {", ".join(alterations)}')
            for name, definition in constraints:
                cursor.execute(f'ALTER TABLE {relation} ADD CONSTRAINT {quote(name)} {definition}')
            for definition in indexes:
                cursor.execute(definition)

            cursor.execute(f'SELECT {select_columns} FROM {relation} ORDER BY {quote("id")}')
            if cursor.fetchall() != original_rows:
                raise RuntimeError(f'Existing record values changed in {table}.')
            cursor.execute(f'SELECT * FROM {relation} LIMIT 0')
            if [column.name for column in cursor.description] != list(order):
                raise RuntimeError(f'Column order verification failed for {table}.')
            cursor.execute('SELECT %s::regclass::oid', [f'public.{table}'])
            if cursor.fetchone()[0] != original_oid:
                raise RuntimeError(f'Table identity changed for {table}.')


def forwards(apps, schema_editor):
    reorder(schema_editor, COLUMN_ORDER)


def backwards(apps, schema_editor):
    reorder(schema_editor, PREVIOUS_ORDER)


class Migration(migrations.Migration):
    dependencies = [('students', '0011_simplify_record_columns')]
    operations = [migrations.RunPython(forwards, backwards)]
