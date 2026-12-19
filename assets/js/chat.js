// SPDX-License-Identifier: MIT
// Every reader of a topic receives the same HTML, so the page marks its own user's messages.
// The template keeps the list scrolled to the bottom with column-reverse.
(() => {
    const chat = document.getElementById("chat");
    if (!chat) return;
    const me = chat.dataset.me;
    const messages = document.getElementById("messages");

    const mark = (node) => {
        if (node.dataset?.author !== me) return;
        node.classList.replace("chat-start", "chat-end");
        node.querySelector(".chat-bubble")?.classList.add("chat-bubble-primary");
    };

    new MutationObserver((records) => {
        records.flatMap((record) => [...record.addedNodes]).forEach(mark);
    }).observe(messages, { childList: true });

    [...messages.children].forEach(mark);
})();
