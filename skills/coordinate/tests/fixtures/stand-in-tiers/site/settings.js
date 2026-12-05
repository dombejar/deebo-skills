// The settings screen. Made-up data only.
const button = document.createElement("button");
button.textContent = "Dark";
button.addEventListener("click", () => { document.querySelector("#out").textContent = "Dark is on"; });
document.querySelector("main").appendChild(button);
