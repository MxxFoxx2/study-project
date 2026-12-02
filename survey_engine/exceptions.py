# Исключения системы опроса

class SurveyException(Exception):
    class Code:
        BLOCK_NOT_FOUND = "BLOCK_NOT_FOUND"
        METHODOLOGY_NOT_FOUND = "METHODOLOGY_NOT_FOUND"
        QUESTION_NOT_FOUND = "QUESTION_NOT_FOUND"
        INVALID_ANSWER = "INVALID_ANSWER"
        SCORING_ERROR = "SCORING_ERROR"
        COLLECTOR_ERROR = "COLLECTOR_ERROR"
        SESSION_ERROR = "SESSION_ERROR"
        NAVIGATION_ERROR = "NAVIGATION_ERROR"
    
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code