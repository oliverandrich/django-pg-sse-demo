// SPDX-License-Identifier: MIT
// Every reader of a topic receives the same HTML, so the page marks its own user's messages.
(() => {
    const chat = document.getElementById("chat");
    if (!chat) return;
    const me = chat.dataset.me;
    const scroller = document.getElementById("scroller");
    const messages = document.getElementById("messages");

    const mark = (node) => {
        if (node.dataset?.author !== me) return false;
        node.classList.replace("chat-start", "chat-end");
        node.querySelector(".chat-bubble")?.classList.add("chat-bubble-primary");
        return true;
    };

    // Updated on scroll, so it holds the position from before a new message changed the height.
    let following = true;
    scroller.addEventListener("scroll", () => {
        following = scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop < 80;
    });

    new MutationObserver((records) => {
        const added = records.flatMap((record) => [...record.addedNodes]);
        const mine = added.filter(mark);
        if (following || mine.length) scroller.scrollTop = scroller.scrollHeight;
    }).observe(messages, { childList: true });

    [...messages.children].forEach(mark);
    scroller.scrollTop = scroller.scrollHeight;
})();
