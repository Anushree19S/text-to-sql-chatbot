
from text_to_sql_chatbot.sql_generator import SQLGenerator


def main():

    generator = SQLGenerator()

    questions = [
        "Show me the top 5 customers by total spending.",

        "What are the total sales for each product category?",

        "Which city has the highest number of customers?",

        "Show me all orders that are still processing.",

        "What is the average order value?"
    ]

    for question in questions:

        print("\n" + "=" * 60)

        print("USER QUESTION:")
        print(question)

        try:

            sql_query = generator.generate_sql(question)

            print("\nGENERATED SQL:")
            print(sql_query)

        except Exception as error:

            print("\nERROR:")
            print(type(error).__name__, error)


if __name__ == "__main__":
    main()
