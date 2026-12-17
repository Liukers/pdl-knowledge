import { getSvgInfo } from "@pureadmin/utils";
import { addIcon } from "@iconify/vue/dist/offline";
import { addIcon as addOnlineIcon } from "@iconify/vue";

import EpHomeFilled from "~icons/ep/home-filled?raw";
import EpCollection from "~icons/ep/collection?raw";
import EpChatDotRound from "~icons/ep/chat-dot-round?raw";
import EpMenu from "~icons/ep/menu?raw";
import RiSearchLine from "~icons/ri/search-line?raw";
import RiInformationLine from "~icons/ri/information-line?raw";
import RiSettings3Line from "~icons/ri/settings-3-line?raw";
import RiSettings4Line from "~icons/ri/settings-4-line?raw";
import RiBarChartBoxLine from "~icons/ri/bar-chart-box-line?raw";
import RiAdminLine from "~icons/ri/admin-line?raw";
import RiShieldKeyholeLine from "~icons/ri/shield-keyhole-line?raw";
import RiFileListLine from "~icons/ri/file-list-line?raw";
import RiLoginBoxLine from "~icons/ri/login-box-line?raw";
import RiGroupLine from "~icons/ri/group-line?raw";
import RiBook2Line from "~icons/ri/book-2-line?raw";
import RiDashboard3Line from "~icons/ri/dashboard-3-line?raw";
import RiFlaskLine from "~icons/ri/flask-line?raw";
import RiArticleLine from "~icons/ri/article-line?raw";

const icons = [
  ["ep/home-filled", EpHomeFilled],
  ["ep/collection", EpCollection],
  ["ep/chat-dot-round", EpChatDotRound],
  ["ep/menu", EpMenu],
  ["ri/search-line", RiSearchLine],
  ["ri/information-line", RiInformationLine],
  ["ri/settings-3-line", RiSettings3Line],
  ["ri/settings-4-line", RiSettings4Line],
  ["ri/bar-chart-box-line", RiBarChartBoxLine],
  ["ri/admin-line", RiAdminLine],
  ["ri/shield-keyhole-line", RiShieldKeyholeLine],
  ["ri/file-list-line", RiFileListLine],
  ["ri/login-box-line", RiLoginBoxLine],
  ["ri/group-line", RiGroupLine],
  ["ri/book-2-line", RiBook2Line],
  ["ri/dashboard-3-line", RiDashboard3Line],
  ["ri/flask-line", RiFlaskLine],
  ["ri/article-line", RiArticleLine]
];

icons.forEach(([name, icon]) => {
  const data = getSvgInfo(icon as string);
  addIcon(name as string, data);
  addOnlineIcon((name as string).replace("/", ":"), data);
});
