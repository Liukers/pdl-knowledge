const Layout = () => import("@/layout/index.vue");
export default {
  path: "/chat",
  name: "Chat",
  component: Layout,
  redirect: "/chat/workbench",
  meta: { title: "问答工作台", icon: "ep/chat-dot-round", rank: 2 },
  children: [
    {
      path: "/chat/workbench",
      name: "ChatWorkbench",
      component: () => import("@/views/chat/index.vue"),
      meta: { title: "问答工作台", icon: "ep/chat-dot-round" }
    }
  ]
} satisfies RouteConfigsTable;
