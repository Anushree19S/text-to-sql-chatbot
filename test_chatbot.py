
from text_to_sql_chatbot.chatbot import TextToSQLChatbot


def main():

    chatbot = TextToSQLChatbot()

    questions = [
        "Show me the top 5 customers by total spending.",
        "Which city has the highest number of customers?",
        "What are the total sales for each product category?",
        "Show me all orders that are still processing.",
        "What is the average order value?"
    ]

    for question in questions:

        print("\n" + "=" * 60)

        try:
            response = chatbot.ask(question)

            print("\nQUESTION:")
            print(response["question"])

            print("\nSQL:")
            print(response["sql"])

            print("\nRESULTS:")

            if response["message"]:
                print(response["message"])

            elif response["results"]:
                for row in response["results"]:
                    print(row)

            else:
                print("No records found.")

        except Exception as error:
            print("\nERROR:")
            print(type(error).__name__, error)


if __name__ == "__main__":
    main()
