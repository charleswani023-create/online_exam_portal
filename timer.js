let time = 60; // seconds

function startTimer() {
  const timer = document.getElementById("timer");
  const interval = setInterval(() => {
    timer.innerText = time;
    time--;
    if (time < 0) {
      clearInterval(interval);
      document.getElementById("examForm").submit();
    }
  }, 1000);
}

window.onload = startTimer;
