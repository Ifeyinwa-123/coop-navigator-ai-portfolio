// Recorded content is static HTML. State lives only in the current document.
const choices = document.querySelectorAll<HTMLButtonElement>("[data-panel]");
function showPanel(id: string) {
  for (const button of choices) {
    const panel = document.getElementById(button.dataset.panel!)!;
    panel.hidden = panel.id !== id;
    button.setAttribute("aria-pressed", String(!panel.hidden));
    button.setAttribute("aria-controls", panel.id);
  }
}
for (const button of choices) {
  button.onclick = () => showPanel(button.dataset.panel!);
}
for (const button of document.querySelectorAll<HTMLButtonElement>("[data-next]")) {
  button.onclick = () => {
    const id = button.dataset.next!;
    showPanel(id);
    const title = document.querySelector<HTMLElement>("#" + id + " h2")!;
    title.focus({preventScroll:true});
    document.querySelector(".workspace")!.scrollIntoView({block:"start"});
  };
}
for (const button of document.querySelectorAll<HTMLButtonElement>("[data-dialog]")) {
  button.setAttribute("aria-haspopup", "dialog");
  button.onclick = () => {
    const dialog = document.getElementById(button.dataset.dialog!) as HTMLDialogElement;
    dialog.showModal();
    dialog.scrollTop = 0;
  };
}
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.querySelector<HTMLButtonElement>(".close")!.onclick = () => dialog.close();
}
const boxes = [...document.querySelectorAll<HTMLInputElement>(".tasks input")];
const resetButton = document.querySelector<HTMLButtonElement>("#reset")!;
function update() {
  const count = boxes.filter(box => box.checked).length;
  document.querySelector("output")!.value = count + " of " + boxes.length + " complete";
  document.querySelector("progress")!.value = count;
  resetButton.disabled = count === 0;
}
function resetChecklist() {
  for (const box of boxes) box.checked = false;
  update();
}
for (const box of boxes) box.onchange = update;
resetButton.onclick = () => { resetChecklist(); boxes[0].focus(); };
showPanel("career");
resetChecklist();
