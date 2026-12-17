
from text_to_sql_chatbot.database import (
    get_tables,
    get_schema,
    get_foreign_keys,
    get_schema_description
)

print("\n========== DATABASE TABLES ==========")

print(get_tables())


print("\n========== DATABASE SCHEMA ==========")

schema = get_schema()

for table, columns in schema.items():
    print(f"\nTable: {table}")

    for column in columns:
        print(column)


print("\n========== FOREIGN KEY RELATIONSHIPS ==========")

for relationship in get_foreign_keys():
    print(relationship)


print("\n========== SCHEMA DESCRIPTION ==========")

print(get_schema_description())
