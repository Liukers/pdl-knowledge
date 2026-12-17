const Layout = () => import("@/layout/index.vue");

export default {
  path: "/knowledge",
  name: "Knowledge",
  component: Layout,
  redirect: "/knowledge/list",
  meta: { title: "知识库", icon: "ep/collection", rank: 1 },
  children: [
    {
      path: "/knowledge/list",
      name: "KnowledgeList",
      component: () => import("@/views/knowledge/index.vue"),
      meta: { title: "知识库列表", icon: "ep/collection" }
    },
    {
      path: "/knowledge/detail/:id",
      name: "KnowledgeDetail",
      component: () => import("@/views/knowledge/detail.vue"),
      meta: { title: "知识库详情", showLink: false }
    }
  ]
} satisfies RouteConfigsTable;
