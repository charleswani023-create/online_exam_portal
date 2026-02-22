let currentQuestion = 0;

document.addEventListener("DOMContentLoaded", function () {

    const questions = document.querySelectorAll(".question");

    function showQuestion(index) {
        questions.forEach((q, i) => {
            q.style.display = (i === index) ? "block" : "none";
        });
    }

    window.nextQuestion = function () {
        if (currentQuestion < questions.length - 1) {
            currentQuestion++;
            showQuestion(currentQuestion);
        }
    };

    window.prevQuestion = function () {
        if (currentQuestion > 0) {
            currentQuestion--;
            showQuestion(currentQuestion);
        }
    };

    showQuestion(currentQuestion);
});

function startTimer(duration) {
    let timer = duration;
    const display = document.getElementById("timer");

    const interval = setInterval(function () {

        let minutes = Math.floor(timer / 60);
        let seconds = timer % 60;
        seconds = seconds < 10 ? "0" + seconds : seconds;

        display.textContent = "Time Remaining: " + minutes + ":" + seconds;

        if (timer <= 0) {
            clearInterval(interval);
            alert("Time is up! Submitting exam.");
            document.getElementById("examForm").submit();
        }

        timer--;

    }, 1000);
}
