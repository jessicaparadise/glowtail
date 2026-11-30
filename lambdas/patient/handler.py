import os


def handler(event, context):
    # Called through its public web address (Function URL)
    if "requestContext" in event and "http" in event["requestContext"]:
        if event.get("rawPath") == "/health":
            if os.environ.get("HEALTHY", "true") == "true":
                return {"statusCode": 200, "body": "healthy"}
            print("Health check failing: HEALTHY switch is off")
            return {"statusCode": 500, "body": "unhealthy"}
        return {"statusCode": 404, "body": "not found"}

    # Called directly (aws lambda invoke)
    if event.get("break"):
                raise Exception("Patient broke on purpose! Used key AKIAIOSFODNN7EXAMPLE, password=hunter2")
    return {"status": "healthy"}